//! WebSocket 实时评论推送路由。

use std::sync::Arc;

use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::State;
use axum::response::IntoResponse;
use serde_json::json;

use crate::state::{status_json, AppState};

pub(crate) async fn ws_comments(
    ws: WebSocketUpgrade,
    State(state): State<Arc<AppState>>,
) -> impl IntoResponse {
    ws.on_upgrade(move |socket| handle_socket(socket, state))
}

async fn handle_socket(mut socket: WebSocket, state: Arc<AppState>) {
    let (id, mut receiver) = state.manager.connect().await;
    let initial = status_json(&state).await;
    let payload = json!({"type": "status", "data": initial}).to_string();
    if socket.send(Message::Text(payload.into())).await.is_err() {
        state.manager.disconnect(id).await;
        return;
    }
    loop {
        tokio::select! {
            message = receiver.recv() => {
                match message {
                    Some(message) => {
                        if socket.send(Message::Text(message.into())).await.is_err() {
                            break;
                        }
                    }
                    None => break,
                }
            }
            incoming = socket.recv() => {
                match incoming {
                    None => break,
                    Some(Ok(_)) => continue,
                    Some(Err(_)) => break,
                }
            }
        }
    }
    state.manager.disconnect(id).await;
}
