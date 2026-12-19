#!/usr/bin/env bash
# Downloads the default models into models/.
#   ./scripts/download_models.sh normal   # canuseeme
#   ./scripts/download_models.sh mini     # canuseeme_mini
#   ./scripts/download_models.sh all
# Re-running skips files that already exist.
set -euo pipefail

VARIANT="${1:-all}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

fetch() {
  local url="$1" dest="$2"
  if [[ -e "$dest" ]]; then echo "skip  $dest"; return; fi
  echo "fetch $dest"
  mkdir -p "$(dirname "$dest")"
  curl -fL --progress-bar -o "$dest.part" "$url"
  mv "$dest.part" "$dest"
}

HF="https://huggingface.co"
ZOO="https://github.com/opencv/opencv_zoo/raw/main/models"

common() {
  fetch "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx" \
        models/vad/silero_vad.onnx
  fetch "$ZOO/face_detection_yunet/face_detection_yunet_2023mar.onnx" \
        models/vision/face_detection_yunet_2023mar.onnx
  fetch "$ZOO/face_recognition_sface/face_recognition_sface_2021dec.onnx" \
        models/vision/face_recognition_sface_2021dec.onnx
  if [[ ! -e models/vision/yolo11n.onnx ]]; then
    echo "note  models/vision/yolo11n.onnx missing. Export it once (Ultralytics, AGPL-3.0):"
    echo "        pip install ultralytics && yolo export model=yolo11n.pt format=onnx imgsz=640"
    echo "        mv yolo11n.onnx models/vision/"
  fi
}

normal() {
  fetch "$HF/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf" models/llm/Qwen3-1.7B-Q4_K_M.gguf
  fetch "$HF/ggerganov/whisper.cpp/resolve/main/ggml-base.bin" models/stt/ggml-base.bin
  local piper="$HF/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium"
  fetch "$piper/es_ES-davefx-medium.onnx" models/tts/es_ES-davefx-medium.onnx
  fetch "$piper/es_ES-davefx-medium.onnx.json" models/tts/es_ES-davefx-medium.onnx.json
}

mini() {
  fetch "$HF/unsloth/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q4_K_M.gguf" models/llm/Qwen3-0.6B-Q4_K_M.gguf
  if [[ ! -d models/stt/vosk-model-small-es-0.42 ]]; then
    fetch "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip" models/stt/vosk-small-es.zip
    unzip -q models/stt/vosk-small-es.zip -d models/stt && rm models/stt/vosk-small-es.zip
  fi
}

common
case "$VARIANT" in
  normal) normal ;;
  mini) mini ;;
  all) normal; mini ;;
  *) echo "usage: $0 [normal|mini|all]"; exit 1 ;;
esac
echo "done"
