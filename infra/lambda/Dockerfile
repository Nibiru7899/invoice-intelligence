# Receipt worker: SQS -> this Lambda -> DynamoDB. Build from the REPO ROOT:
#   docker build -f infra/lambda/Dockerfile -t invoice-intel-worker .
# (or `make lambda-build`). The ONNX model must already be exported to models/onnx/.
FROM public.ecr.aws/lambda/python:3.12

# Match ONNX Runtime / OpenCV threads to the vCPUs Lambda gives at 2048 MB (~1.2 vCPU; 1 vCPU per
# 1,769 MB). Terraform can override these per function.
ENV OMP_NUM_THREADS=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY infra/lambda/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
 && pip install --no-cache-dir --no-deps rapidocr-onnxruntime==1.4.4 \
 && python -c "import onnxruntime, cv2, tokenizers, rapidocr_onnxruntime" \
 && ! python -c "import torch" 2>/dev/null \
 && ! python -c "import transformers" 2>/dev/null \
 && ! python -c "import paddle" 2>/dev/null \
 && rm /tmp/requirements.txt

# App code: src/ (the one pipeline), configs/ (frozen gate settings), the exported model.
COPY src/ ${LAMBDA_TASK_ROOT}/src/
COPY configs/ ${LAMBDA_TASK_ROOT}/configs/
COPY models/onnx/ ${LAMBDA_TASK_ROOT}/models/onnx/
COPY models/model_card.json ${LAMBDA_TASK_ROOT}/models/model_card.json
COPY infra/lambda/handler.py ${LAMBDA_TASK_ROOT}/handler.py

CMD ["handler.lambda_handler"]
