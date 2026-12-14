"""One reviewed offline generator. No dynamic imports, discovery or model installation."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from unicodedata import category
from uuid import uuid4

from .registry import CapabilityInterface, CapabilityRegistry, PrivacyImpact
from .routing import RouteRequest, _rank, reserve_route


@dataclass(frozen=True)
class ImagePrompt:
    provider_id: str
    text: str = field(repr=False)
    size: tuple[int, int]
    request_id: str = field(default_factory=lambda: uuid4().hex)


class LocalImages:
    """Trusted bootstrap supplies a reviewed generator and an independent policy check."""
    def __init__(self, db, review, *, generate, permitted, memory_mib,
                 clock=lambda: datetime.now(timezone.utc)):
        offer = review.provider
        if (offer.capability_id != 'image-generation' or offer.interface is not CapabilityInterface.LOCAL
                or offer.privacy_impact is not PrivacyImpact.LOCAL_ONLY or offer.account_required
                or not callable(generate) or not callable(permitted)
                or type(memory_mib) is not int or memory_mib < 1):
            raise ValueError('Expected a reviewed local image generator')
        self.db = db
        self.review = review
        self._registry = CapabilityRegistry([offer])
        self._request = RouteRequest('image-generation', 'text/plain', 'image/png', memory_mib, 1, 'images')
        self._generate = generate
        self._permitted = permitted
        self._clock = clock
        self._lock = Lock()

    def prepare(self, text, size):
        if (type(text) is not str or not text.strip() or len(text) > 1500
                or any(category(c) in ('Cf', 'Cs', 'Cc') and c != '\n' for c in text)
                or type(size) is not tuple or len(size) != 2
                or any(type(v) is not int or not 256 <= v <= 2048 or v % 64 for v in size)
                or not _rank(self._registry, self._request, (self.review,), self._clock())[0]):
            raise ValueError('Invalid prompt or unavailable offer')
        return ImagePrompt(self.review.provider.provider_id, text, size)

    def run(self, prompt, *, confirmed, current):
        if (type(prompt) is not ImagePrompt or confirmed is not True
                or prompt.provider_id != self.review.provider.provider_id
                or not self._lock.acquire(blocking=False)):
            return None
        try:
            if current() is not True:
                return None
            self.prepare(prompt.text, prompt.size)
            if self._permitted(prompt) is not True or current() is not True:
                return None
            route = reserve_route(self.db, self._registry, self._request, (self.review,),
                                  request_id=prompt.request_id, now=self._clock())
            if route is None or current() is not True:
                return None
            data = self._generate(prompt, current)
            if type(data) is bytes and len(data) <= 20 * 1024 * 1024 and current() is True:
                return route, data
            return None
        finally:
            self._lock.release()


def offline_pipeline(pipeline):
    """Adapt an already loaded, reviewed local text-to-image pipeline with safety flags."""
    from io import BytesIO
    from PIL import Image

    def generate(prompt, current):
        if current() is not True:
            return None
        width, height = prompt.size
        result = pipeline(prompt=prompt.text, width=width, height=height,
                          num_images_per_prompt=1, output_type='pil')
        flags = getattr(result, 'nsfw_content_detected', None)
        if (current() is not True or type(flags) is not list or len(flags) != 1 or flags[0] is not False
                or type(result.images) is not list or len(result.images) != 1):
            return None
        image = result.images[0]
        if not isinstance(image, Image.Image) or image.size != prompt.size or image.mode not in ('RGB', 'RGBA'):
            return None
        output = BytesIO()
        Image.frombytes(image.mode, image.size, image.tobytes()).save(output, format='PNG')
        return output.getvalue()

    return generate
