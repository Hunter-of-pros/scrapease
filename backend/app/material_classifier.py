from __future__ import annotations

from typing import Dict, List, Tuple

import cv2
import numpy as np
import open_clip
import torch
from PIL import Image

from .config import (
    CLIP_MIN_MARGIN,
    CLIP_MIN_PROB,
    CLIP_MODEL_NAME,
    CLIP_PRETRAINED,
    OBJECT_DETECTION_CLASSES,
    UNKNOWN_MESSAGE,
)

MATERIAL_PROMPTS: Dict[str, List[str]] = {
    "Plastic": [
        "close up of molded plastic material, polymer bottle, or plastic casing",
        "clear or opaque PET plastic bottle, plastic pen body, or plastic packaging",
        "smooth synthetic plastic surface",
    ],
    "Metal": [
        "close up of metallic surface, brushed aluminum, silver, gold, or stainless steel",
        "metal jewelry bracelet, metal key, metal coin, or aluminum soda can",
        "shiny reflective metal object",
    ],
    "E-waste": [
        "electronic device, smartphone screen, printed circuit board, or insulated USB cable",
        "electronic charger, power adapter, or battery component",
        "discarded electronic hardware e-waste",
    ],
    "Paper": [
        "printed newspaper, fibrous paper sheet, or book pages",
        "matte thin paper material or paper card",
    ],
    "Cardboard": [
        "brown corrugated cardboard box or thick paperboard carton",
        "fluted corrugated cardboard packaging",
    ],
    "Glass": [
        "transparent or tinted rigid glass bottle or glass jar with specular refraction",
        "smooth solid glass container",
    ],
    "Organic": [
        "close up of edible fruit, banana, apple, or fresh vegetable",
        "kitchen food scraps or biodegradable food waste on a plate",
    ],
}

MULTI_MATERIAL_ELIGIBLE = {
    "pen",
    "pencil",
    "charger",
    "usb cable",
    "wallet",
    "key",
    "id card",
    "mobile phone",
}

OBJECT_PROMPT_EXTRA = [
    "background clutter or unidentifiable object",
    "human hand, wrist, arm, or face",
    "empty desk, table, wall, or clothing background",
]


class ClipMaterialClassifier:
    """Zero-shot OpenCLIP object + material classifier over cropped bounding boxes."""

    def __init__(self, device: str) -> None:
        self.device = device
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            CLIP_MODEL_NAME,
            pretrained=CLIP_PRETRAINED,
            device=device,
        )
        self.model.eval()
        self.tokenizer = open_clip.get_tokenizer(CLIP_MODEL_NAME)

        self.categories = list(MATERIAL_PROMPTS.keys())
        self.text_features = self._encode_material_prompts()

        self.object_labels = list(OBJECT_DETECTION_CLASSES) + OBJECT_PROMPT_EXTRA
        self.object_features = self._encode_object_prompts(self.object_labels)

    @torch.no_grad()
    def _encode_material_prompts(self) -> torch.Tensor:
        embeddings = []
        for cat in self.categories:
            prompts = MATERIAL_PROMPTS[cat]
            tokens = self.tokenizer(prompts).to(self.device)
            feats = self.model.encode_text(tokens)
            feats = feats / feats.norm(dim=-1, keepdim=True)
            mean_feat = feats.mean(dim=0)
            mean_feat = mean_feat / mean_feat.norm()
            embeddings.append(mean_feat)
        return torch.stack(embeddings, dim=0)

    @torch.no_grad()
    def _encode_object_prompts(self, labels: List[str]) -> torch.Tensor:
        descriptive: Dict[str, List[str]] = {
            "bracelet": [
                "a photo of a wrist bracelet or bangle",
                "a circular metal or beaded bracelet jewelry",
            ],
            "key": [
                "a photo of a metal house key or keyring",
                "a small toothed metal key on a keychain",
            ],
            "id card": [
                "a photo of a rectangular plastic ID card, access badge, or credit card",
                "a flat printed identification card held in hand or on a desk",
            ],
            "wallet": [
                "a photo of a folded leather or fabric wallet or small coin purse",
                "a pocket wallet or zippered small purse",
            ],
            "coin": [
                "a close up photo of a round metal coin",
                "a small circular silver, gold, or copper currency coin",
            ],
            "pen": [
                "a photo of a ballpoint pen or marker",
                "a slender plastic or metal writing pen",
            ],
            "pencil": ["a photo of a wooden pencil"],
            "bottle": [
                "a photo of a plastic or glass bottle",
                "a beverage bottle with cap",
            ],
            "metal can": [
                "a photo of an aluminum soda can or tin can",
                "a cylindrical metallic beverage or food can",
            ],
            "mobile phone": [
                "a photo of a smartphone or mobile phone with a screen",
                "a handheld rectangular smartphone",
            ],
            "circuit board": ["a photo of a green electronic printed circuit board"],
            "charger": ["a photo of a phone wall charger or power adapter"],
            "usb cable": ["a photo of a USB charging cable or wire"],
            "battery": ["a photo of a cylindrical or rectangular battery"],
            "cardboard box": ["a photo of a brown corrugated cardboard box"],
            "newspaper": ["a photo of a folded printed newspaper"],
            "paper sheet": ["a photo of a flat sheet of paper"],
            "plastic bag": ["a photo of a crinkled plastic bag or wrapper"],
            "fruit": ["a photo of a fresh fruit"],
            "vegetable": ["a photo of a fresh vegetable"],
            "background clutter or unidentifiable object": [
                "an empty desk, wall, or blurry background clutter with no clear object"
            ],
            "human hand, wrist, arm, or face": [
                "a human hand, fingers, wrist, arm, or face without any waste object"
            ],
            "empty desk, table, wall, or clothing background": [
                "a plain wooden desk, table surface, wall, or shirt fabric background"
            ],
        }
        embeddings = []
        for lbl in labels:
            prompts = descriptive.get(lbl, [f"a photo of a {lbl}"])
            tokens = self.tokenizer(prompts).to(self.device)
            feats = self.model.encode_text(tokens)
            feats = feats / feats.norm(dim=-1, keepdim=True)
            mean_feat = feats.mean(dim=0)
            mean_feat = mean_feat / mean_feat.norm()
            embeddings.append(mean_feat)
        return torch.stack(embeddings, dim=0)

    @torch.no_grad()
    def classify_crops(
        self,
        crops_bgr: List[np.ndarray],
        object_labels: List[str] | None = None,
    ) -> List[Tuple[str, float, str | None, str, float]]:
        """
        Batch-classifies BGR crops in a single image-encoder pass.
        Returns [(material_cat, material_prob, optional_msg, clip_obj_label, clip_obj_prob), ...].
        """
        if not crops_bgr:
            return []

        tensors = []
        for crop in crops_bgr:
            rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(rgb)
            tensors.append(self.preprocess(pil_img))

        batch = torch.stack(tensors, dim=0).to(self.device)
        img_feats = self.model.encode_image(batch)
        img_feats = img_feats / img_feats.norm(dim=-1, keepdim=True)

        mat_probs = (100.0 * img_feats @ self.text_features.T).softmax(dim=-1).cpu().numpy()
        obj_probs = (100.0 * img_feats @ self.object_features.T).softmax(dim=-1).cpu().numpy()

        results: List[Tuple[str, float, str | None, str, float]] = []
        for idx, (m_row, o_row) in enumerate(zip(mat_probs, obj_probs)):
            # Object prediction
            o_top_idx = int(np.argmax(o_row))
            clip_obj_label = self.object_labels[o_top_idx]
            clip_obj_prob = float(o_row[o_top_idx])

            # Material prediction
            sorted_idx = np.argsort(m_row)[::-1]
            top1_idx = int(sorted_idx[0])
            top2_idx = int(sorted_idx[1])
            top1_prob = float(m_row[top1_idx])
            top2_prob = float(m_row[top2_idx])
            margin = top1_prob - top2_prob

            obj_name = (object_labels[idx] if object_labels else clip_obj_label).lower().strip()

            if (
                obj_name in MULTI_MATERIAL_ELIGIBLE
                and top1_prob >= 0.24
                and top2_prob >= 0.20
                and margin < CLIP_MIN_MARGIN
                and (top1_prob + top2_prob) >= 0.50
            ):
                results.append(
                    ("Mixed Material", round((top1_prob + top2_prob) * 0.65, 4), None, clip_obj_label, clip_obj_prob)
                )
            elif top1_prob < CLIP_MIN_PROB or margin < CLIP_MIN_MARGIN:
                results.append(("Other/Unknown", top1_prob, UNKNOWN_MESSAGE, clip_obj_label, clip_obj_prob))
            else:
                results.append((self.categories[top1_idx], top1_prob, None, clip_obj_label, clip_obj_prob))

        return results
