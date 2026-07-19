import io
import os

import torch
from PIL import Image
from torchvision import transforms
from torchvision.models import efficientnet_b0, mobilenet_v2, resnet50

from app.config import MODEL_DIR

_MODEL_BUILDERS = {
    "efficientnet_b0": efficientnet_b0,
    "mobilenet_v2": mobilenet_v2,
    "resnet50": resnet50,
}

CHECKPOINT_PATH = os.path.join(MODEL_DIR, "fruit_ripeness_efficientnet_b0.pth")

_model = None
_class_names: list[str] = []
_transform = None


def _build_model(model_name: str, num_classes: int):
    builder = _MODEL_BUILDERS[model_name]
    model = builder(weights=None)
    if model_name == "efficientnet_b0":
        in_features = model.classifier[1].in_features
        model.classifier[1] = torch.nn.Linear(in_features, num_classes)
    elif model_name == "mobilenet_v2":
        in_features = model.classifier[1].in_features
        model.classifier[1] = torch.nn.Linear(in_features, num_classes)
    elif model_name == "resnet50":
        in_features = model.fc.in_features
        model.fc = torch.nn.Linear(in_features, num_classes)
    return model


def load_vision_model():
    global _model, _class_names, _transform
    if _model is not None:
        return

    checkpoint = torch.load(CHECKPOINT_PATH, map_location="cpu", weights_only=False)
    _class_names = checkpoint["class_names"]
    img_size = checkpoint["img_size"]

    model = _build_model(checkpoint["model_name"], len(_class_names))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    _model = model

    _transform = transforms.Compose(
        [
            transforms.Resize((img_size, img_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )


def predict_ripeness(image_bytes: bytes) -> dict:
    if _model is None:
        load_vision_model()

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    input_tensor = _transform(image).unsqueeze(0)

    with torch.no_grad():
        logits = _model(input_tensor)
        probabilities = torch.softmax(logits, dim=1)[0]
        confidence, predicted_idx = torch.max(probabilities, dim=0)

    return {
        "ripeness_class": _class_names[predicted_idx.item()],
        "confidence_score": round(confidence.item(), 4),
    }
