"""ComfyUI-ModelPulse: Live visual execution & sampling telemetry plugin."""

from .modelpulse import hooks, server
from .modelpulse.nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

try:
    from server import PromptServer
except ImportError:
    PromptServer = None

if PromptServer is not None and getattr(PromptServer, "instance", None) is not None:
    server.register_routes()
    hooks.install_hooks(PromptServer.instance)

WEB_DIRECTORY = "./web"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
