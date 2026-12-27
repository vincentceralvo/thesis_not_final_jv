# CatVTON with the versions its authors pinned. Needs an NVIDIA GPU with 8 GB of memory or more.
FROM python:3.9-slim-bookworm
ARG CATVTON_CODE_REVISION=24a6952918a8c6168b89ae32ad61e7e447e3987b
RUN apt-get update && apt-get install -y --no-install-recommends git g++ ninja-build libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir torch==2.0.1 torchvision==0.15.2 --index-url https://download.pytorch.org/whl/cu118
COPY requirements-gpu.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements-gpu.txt
# The official demo code, at a fixed revision. It carries the DensePose and SCHP code the masker needs.
RUN python -c "from huggingface_hub import snapshot_download as d; d('zhengchong/CatVTON', repo_type='space', revision='${CATVTON_CODE_REVISION}', local_dir='/opt/catvton', local_dir_use_symlinks=False)" \
 && python -c "import os; assert os.path.exists('/opt/catvton/model/pipeline.py') and os.path.exists('/opt/catvton/utils.py')"
WORKDIR /opt/service
COPY catvton_service catvton_service
COPY gpu_server.py .
ENV CATVTON_CODE_DIR=/opt/catvton HF_HOME=/weights PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["uvicorn", "gpu_server:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
