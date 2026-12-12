//! AI 问答路由：基于评论记录检索来源并以 SSE 流式返回。

use std::convert::Infallible;
use std::sync::Arc;

use axum::extract::State;
use axum::http::{header, HeaderName, HeaderValue};
use axum::response::sse::{Event, Sse};
use axum::response::{IntoResponse, Response};
use axum::Json;
use futures_util::StreamExt;
use serde_json::{json, Value};
use tokio_stream::wrappers::UnboundedReceiverStream;

use super::{unprocessable, ApiError};
use crate::ai::AiRequest;
use crate::config::{EVIDENCE_LIMIT, EVIDENCE_SNIPPET_CHARS};
use crate::evidence::{build_evidence_text, evidence_snippet, select_evidence};
use crate::models::AskRequest;
use crate::state::AppState;

pub(crate) async fn ask(
    State(state): State<Arc<AppState>>,
    Json(request): Json<AskRequest>,
) -> Result<Response, ApiError> {
    if request.question.is_empty() {
        return Err(unprocessable("question"));
    }
    let (sender, receiver) = tokio::sync::mpsc::unbounded_channel::<Result<Event, Infallible>>();
    let task_state = state.clone();
    tokio::spawn(async move {
        let send = |event: Event| {
            let sender = sender.clone();
            async move {
                let _ = sender.send(Ok(event));
            }
        };
        let (comments_text, truncated) = task_state.store.for_ai_prompt().await;
        if comments_text.is_empty() {
            send(Event::default().event("error").data(
                json!({"message": "尚未监听到任何评论，请先开始监听"}).to_string(),
            ))
            .await;
            return;
        }
        if !task_state.ai.ready() {
            send(Event::default().event("error").data(
                json!({"message": "DEEPSEEK_API_KEY 未配置，请在 .env 中设置后重启"}).to_string(),
            ))
            .await;
            return;
        }
        let comments = task_state.store.get_all().await;
        let question = request.question.clone();
        let contextual = !request.history.is_empty();
        let (evidence, sufficient) = tokio::task::spawn_blocking(move || {
            select_evidence(&question, &comments, EVIDENCE_LIMIT, contextual)
        })
        .await
        .unwrap_or_else(|_| (Vec::new(), false));
        let evidence_payload: Vec<Value> = evidence
            .iter()
            .map(|comment| {
                json!({
                    "id": comment.id,
                    "nickname": comment.nickname,
                    "content": evidence_snippet(&comment.content, EVIDENCE_SNIPPET_CHARS),
                    "timestamp": comment.timestamp
                })
            })
            .collect();
        let meta = json!({
            "truncated": truncated,
            "evidence": evidence_payload,
            "evidence_sufficient": sufficient
        });
        send(Event::default().event("meta").data(meta.to_string())).await;
        if !sufficient {
            send(Event::default().event("delta").data(
                json!({"text": "证据不足：评论记录中没有找到与问题相关的来源，暂不生成结论。"})
                    .to_string(),
            ))
            .await;
            send(Event::default().event("done").data("{}")).await;
            return;
        }
        let evidence_text = build_evidence_text(&evidence);
        let stream = task_state.ai.ask_stream(AiRequest {
            question: request.question.clone(),
            comments_text,
            history: request.history.clone(),
            truncated,
            evidence_text,
        });
        let mut stream = stream;
        while let Some(item) = stream.next().await {
            match item {
                Ok(text) => {
                    send(Event::default().event("delta").data(
                        json!({"text": text}).to_string(),
                    ))
                    .await;
                }
                Err(error) => {
                    send(Event::default().event("error").data(
                        json!({"message": format!("AI 请求失败：{error}")}).to_string(),
                    ))
                    .await;
                    return;
                }
            }
        }
        send(Event::default().event("done").data("{}")).await;
    });

    let stream = UnboundedReceiverStream::new(receiver);
    let mut response = Sse::new(stream).into_response();
    response.headers_mut().insert(
        header::CONTENT_TYPE,
        HeaderValue::from_static("text/event-stream; charset=utf-8"),
    );
    response
        .headers_mut()
        .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-cache"));
    response.headers_mut().insert(
        HeaderName::from_static("x-accel-buffering"),
        HeaderValue::from_static("no"),
    );
    Ok(response)
}
