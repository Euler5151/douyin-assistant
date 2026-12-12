//! 浏览器启动、Edge 发现与页面初始化。

use std::path::PathBuf;
use std::sync::Arc;

use chromiumoxide::browser::{Browser, BrowserConfig};
use chromiumoxide::cdp::js_protocol::runtime::{
    AddBindingParams, CallArgument, CallFunctionOnParams,
};
use chromiumoxide::handler::viewport::Viewport;
use chromiumoxide::page::Page;
use futures_util::StreamExt;
use serde_json::Value;
use tokio::sync::Mutex;

use super::cdp::Inner;
use super::comments::spawn_binding_listener;
use super::scripts::LAUNCH_ARGS;
use crate::config::{self, Config};

/// 启动或复用持久化浏览器上下文，返回采集页面。
pub(crate) async fn ensure_browser(
    inner: &Arc<Mutex<Inner>>,
    config: &Config,
) -> Result<Page, String> {
    let mut guard = inner.lock().await;
    if let Some(page) = &guard.page {
        return Ok(page.clone());
    }
    let executable = find_edge_executable()?;
    let mut builder = BrowserConfig::builder()
        .with_head()
        .window_size(1600, 900)
        .viewport(Viewport {
            width: 1600,
            height: 900,
            device_scale_factor: None,
            emulating_mobile: false,
            is_landscape: false,
            has_touch: false,
        })
        .user_data_dir(&config.browser_data_dir)
        .chrome_executable(&executable);
    for arg in LAUNCH_ARGS {
        builder = builder.arg((*arg).to_string());
    }
    builder = builder.arg("--lang=zh-CN");
    let browser_config = builder
        .build()
        .map_err(|error| format!("浏览器配置失败：{error}"))?;
    let (browser, mut handler) = Browser::launch(browser_config)
        .await
        .map_err(|error| format!("浏览器启动失败：{error}"))?;
    let handler_task = tokio::spawn(async move {
        while let Some(event) = handler.next().await {
            if event.is_err() {
                break;
            }
        }
    });
    let page = browser
        .new_page("about:blank")
        .await
        .map_err(|error| format!("创建页面失败：{error}"))?;
    page.add_init_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});",
    )
    .await
    .map_err(|error| format!("注入初始化脚本失败：{error}"))?;
    for name in ["__onNewComments", "__onAudioChunk"] {
        page.execute(AddBindingParams::new(name))
            .await
            .map_err(|error| format!("注册页面回调失败：{error}"))?;
    }
    let binding_task = spawn_binding_listener(page.clone(), inner.clone());
    guard.browser = Some(browser);
    guard.handler_task = Some(handler_task);
    guard.binding_task = Some(binding_task);
    guard.page = Some(page.clone());
    Ok(page)
}

/// 注入 CSS 隐藏登录遮罩（登录弹窗由用户主动处理，遮罩仅避免挡住页面）。
pub(crate) async fn hide_login_masks(page: &Page) -> Result<(), String> {
    let css = config::LOGIN_MASK_SELECTORS
        .iter()
        .map(|selector| format!("{selector} {{ display: none !important; }}"))
        .collect::<Vec<_>>()
        .join("\n");
    let css_json = serde_json::to_string(&css).map_err(|error| error.to_string())?;
    let expression = format!(
        r#"(() => {{
  const css = {css_json};
  let style = document.getElementById('__hide_masks');
  if (!style) {{
    style = document.createElement('style');
    style.id = '__hide_masks';
    document.head.appendChild(style);
  }}
  style.textContent = css;
  if (!window.__maskStyleTimer) {{
    window.__maskStyleTimer = setInterval(() => {{
      let current = document.getElementById('__hide_masks');
      if (!current) {{
        current = document.createElement('style');
        current.id = '__hide_masks';
        current.textContent = css;
        document.head.appendChild(current);
      }}
    }}, 1000);
  }}
}})()"#
    );
    page.evaluate(expression)
        .await
        .map_err(|error| format!("隐藏登录遮罩失败：{error}"))?;
    Ok(())
}

/// 构造页面 JS 函数调用参数。
pub(crate) fn call_params(function: &str, arguments: &[Value]) -> CallFunctionOnParams {
    let mut builder = CallFunctionOnParams::builder().function_declaration(function);
    for argument in arguments {
        builder = builder.argument(
            CallArgument::builder()
                .value(argument.clone())
                .build(),
        );
    }
    builder.build().expect("JS 调用参数")
}

fn find_edge_executable() -> Result<PathBuf, String> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    for key in ["PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"] {
        if let Ok(root) = std::env::var(key) {
            candidates.push(
                PathBuf::from(root)
                    .join("Microsoft")
                    .join("Edge")
                    .join("Application")
                    .join("msedge.exe"),
            );
        }
    }
    for candidate in candidates {
        if candidate.is_file() {
            return Ok(candidate);
        }
    }
    Err("未找到 Microsoft Edge，请确认已安装".to_string())
}
