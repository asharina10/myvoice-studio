"""
MyVoice Studio - Main Application Entrypoint
Handles smart port detection, browser launching, and server execution.
"""

import os
import socket
import sys
import webbrowser
import logging
import gradio as gr
from ui.app import create_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("MyVoiceStudio")


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Checks whether the specified port is already bound."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def find_available_port(start_port: int = 7860, max_attempts: int = 25) -> int:
    """Finds the first available port starting from start_port."""
    for p in range(start_port, start_port + max_attempts):
        if not is_port_in_use(p):
            return p
    return start_port


def main():
    logger.info("Initializing MyVoice Studio...")
    # Cloud environment detection (Render, Railway, Hugging Face, or PORT env)
    is_cloud = bool(os.environ.get("RENDER") or os.environ.get("PORT") or os.environ.get("SPACE_ID"))
    host = "0.0.0.0" if is_cloud else os.environ.get("HOST", "127.0.0.1")

    port_env = os.environ.get("PORT")
    if port_env:
        port = int(port_env)
    else:
        port = find_available_port(7860)

    server_url = f"http://{host}:{port}"
    logger.info(f"MyVoice Studio is launching on {server_url} (cloud_mode={is_cloud})")
    print("\n" + "=" * 65)
    print("   🎙️  MYVOICE STUDIO - AI YOUTUBE VIDEO CREATOR")
    print("=" * 65)
    print(f"   Server URL: {server_url}")
    print("   Press CTRL+C to stop the application server.")
    print("=" * 65 + "\n")

    # Automatically open browser only in local mode
    if not is_cloud:
        try:
            webbrowser.open(f"http://127.0.0.1:{port}")
        except Exception:
            pass

    demo = create_app()
    demo.launch(
        server_name=host,
        server_port=port,
        show_error=True,
        share=False,
        theme=gr.themes.Soft(primary_hue="blue", neutral_hue="slate"),
    )


if __name__ == "__main__":
    main()
