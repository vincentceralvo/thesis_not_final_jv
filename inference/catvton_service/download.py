"""Download the official weights once: python -m catvton_service.download"""
from huggingface_hub import snapshot_download

from .config import Config

if __name__ == "__main__":
    config = Config()
    for repo in (config.weights, config.base_model):
        print("saved", repo, "in", snapshot_download(repo), flush=True)
