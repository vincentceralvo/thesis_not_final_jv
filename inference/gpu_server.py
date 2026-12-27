"""Run on your own GPU machine: uvicorn gpu_server:app --host 0.0.0.0 --port 8080 (always one worker)."""
import logging

from catvton_service.config import Config
from catvton_service.engine import CatVTONEngine
from catvton_service.jobs import LocalJobs
from catvton_service.server import create_app

logging.basicConfig(level=logging.INFO)
config = Config()
app = create_app(LocalJobs(CatVTONEngine(config), config), config)
