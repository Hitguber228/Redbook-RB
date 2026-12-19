"""
Утилита пересборки мультипрототипного векторного индекса assets/ai/species_index.npz.

Сохраняет все 515 видов Красной книги Беларуси и позволяет без переобучения модели:
1. Добавлять реальные полевые фотографии в assets/ai/field_photos/<species_id>/*.jpg
   (добавляются как дополнительные прототипы вида в proto_embeddings).
2. Добавлять фотографии обычных не-краснокнижных видов в assets/ai/common_species/<common_id>/*.jpg
   (сохраняются в common_embeddings / common_ids для отсечения частых двойников).
"""

import json
import os
from typing import List
import numpy as np
import onnxruntime as ort
from PIL import Image

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
AI_DIR = os.path.join(ROOT_DIR, "assets", "ai")
MODEL_PATH = os.path.join(AI_DIR, "mobilenetv3_large.onnx")
INDEX_PATH = os.path.join(AI_DIR, "species_index.npz")
FIELD_PHOTOS_DIR = os.path.join(AI_DIR, "field_photos")
COMMON_DIR = os.path.join(AI_DIR, "common_species")

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1, 3, 1, 1)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1, 3, 1, 1)
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def _embed_image(session: ort.InferenceSession, img_path: str) -> np.ndarray:
    with Image.open(img_path) as img:
        rgb = img.convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
        arr = (np.transpose(np.array(rgb, dtype=np.float32) / 255.0, (2, 0, 1))[None, ...] - MEAN) / STD
    input_name = session.get_inputs()[0].name
    vec = session.run(None, {input_name: arr.astype(np.float32)})[0][0]
    norm = np.linalg.norm(vec)
    return (vec / norm if norm > 1e-6 else vec).astype(np.float32)


def _iter_images(folder: str) -> List[str]:
    if not os.path.isdir(folder):
        return []
    return [
        os.path.join(folder, fn)
        for fn in sorted(os.listdir(folder))
        if os.path.splitext(fn)[1].lower() in IMAGE_EXTS
    ]


def build_index(
    model_path: str = MODEL_PATH,
    index_path: str = INDEX_PATH,
    field_photos_dir: str = FIELD_PHOTOS_DIR,
    common_dir: str = COMMON_DIR,
) -> dict:
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"ONNX model not found: {model_path}")
    if not os.path.exists(index_path):
        raise FileNotFoundError(f"Base species index not found: {index_path}")

    session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
    with np.load(index_path) as base:
        ids = list(base["ids"])
        embeddings = np.array(base["embeddings"], dtype=np.float32)
        proto_embs = list(np.array(base["proto_embeddings"], dtype=np.float32))
        proto_ids = list(base["proto_ids"])

    # 1. Добавляем реальные полевые фотографии из assets/ai/field_photos/<species_id>/
    added_field = 0
    valid_id_set = set(ids)
    if os.path.isdir(field_photos_dir):
        for sp_id in sorted(os.listdir(field_photos_dir)):
            if sp_id not in valid_id_set:
                continue
            for img_path in _iter_images(os.path.join(field_photos_dir, sp_id)):
                try:
                    vec = _embed_image(session, img_path)
                    proto_embs.append(vec)
                    proto_ids.append(sp_id)
                    added_field += 1
                except Exception as exc:
                    print(f"[field_photos] skip {img_path}: {exc}")

    # 2. Добавляем обычные (не-краснокнижные) виды из assets/ai/common_species/<common_id>/
    common_embs: List[np.ndarray] = []
    common_ids: List[str] = []
    catalog_path = os.path.join(common_dir, "catalog.json")
    known_common = set()
    if os.path.exists(catalog_path):
        with open(catalog_path, "r", encoding="utf-8") as f:
            known_common = {item["id"] for item in json.load(f)}

    if os.path.isdir(common_dir):
        for cid in sorted(os.listdir(common_dir)):
            sub = os.path.join(common_dir, cid)
            if not os.path.isdir(sub):
                continue
            if known_common and cid not in known_common:
                continue
            for img_path in _iter_images(sub):
                try:
                    vec = _embed_image(session, img_path)
                    common_embs.append(vec)
                    common_ids.append(cid)
                except Exception as exc:
                    print(f"[common_species] skip {img_path}: {exc}")

    common_arr = (
        np.vstack(common_embs).astype(np.float32)
        if common_embs
        else np.zeros((0, embeddings.shape[1]), dtype=np.float32)
    )

    np.savez_compressed(
        index_path,
        ids=np.array(ids),
        embeddings=embeddings,
        proto_embeddings=np.vstack(proto_embs).astype(np.float32),
        proto_ids=np.array(proto_ids),
        common_embeddings=common_arr,
        common_ids=np.array(common_ids),
    )

    return {
        "species_count": len(ids),
        "total_prototypes": len(proto_ids),
        "added_field_photos": added_field,
        "common_prototypes": len(common_ids),
    }


if __name__ == "__main__":
    os.makedirs(FIELD_PHOTOS_DIR, exist_ok=True)
    os.makedirs(COMMON_DIR, exist_ok=True)
    stats = build_index()
    print("Rebuilt species_index.npz:", stats)
