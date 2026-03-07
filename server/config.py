# UACP Service Configuration
# Edit these values to customize the identity and capabilities of this node.

SERVICE_ID       = "uacp://demo.service.001"
SERVICE_VERSION  = "1.0"
SERVICE_SKILLS   = ["echo", "ping", "info"]
SERVICE_ENDPOINT = "http://localhost:8000"   # Base URL other nodes use to reach this service

HOST = "0.0.0.0"
PORT = 8000

# Phase 2 — External Registry
# Set to the base URL of a standalone UACP registry to auto-register on startup.
# Leave empty to skip external registration (embedded registry still works).
# Example: "http://localhost:9000"
REGISTRY_URL = ""
