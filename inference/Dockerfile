# CatVTON with the versions its authors pinned. Needs an NVIDIA GPU with 8 GB of memory or more.
# The official code carries a file compiled for Python 3.9, so the model runs in its own Python 3.9 at /opt/py39.
# The image's main Python is newer because Modal (modal_app.py) no longer supports 3.9. The two never share packages.
FROM python:3.12-slim-bookworm
ARG CATVTON_CODE_REVISION=24a6952918a8c6168b89ae32ad61e7e447e3987b
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_NO_CACHE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends git g++ libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv "httpx>=0.28" && uv venv --python 3.9 /opt/py39
RUN uv pip install --python /opt/py39 torch==2.0.1 torchvision==0.15.2 --index-url https://download.pytorch.org/whl/cu118
COPY requirements-gpu.txt /tmp/
RUN uv pip install --python /opt/py39 -r /tmp/requirements-gpu.txt
# The official demo code, at a fixed revision. It carries the DensePose and SCHP code the masker needs.
RUN /opt/py39/bin/python -c "from huggingface_hub import snapshot_download as d; d('zhengchong/CatVTON', repo_type='space', revision='${CATVTON_CODE_REVISION}', local_dir='/opt/catvton', local_dir_use_symlinks=False)" \
 && test -f /opt/catvton/model/pipeline.py && test -f /opt/catvton/utils.py
WORKDIR /opt/service
COPY catvton_service catvton_service
COPY gpu_server.py .
COPY tests/check_model.py tests/check_model.py
ENV CATVTON_CODE_DIR=/opt/catvton HF_HOME=/weights
EXPOSE 8080
CMD ["/opt/py39/bin/python", "-m", "uvicorn", "gpu_server:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
