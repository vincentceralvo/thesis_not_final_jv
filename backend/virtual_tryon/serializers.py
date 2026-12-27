from rest_framework import serializers

from common import storage

from .models import TryOnSession


class TryOnSerializer(serializers.ModelSerializer):
    """One try-on. Photo links are signed and stop working after ten minutes."""

    product = serializers.SerializerMethodField()
    person_url = serializers.SerializerMethodField()
    garment_url = serializers.SerializerMethodField()
    result_url = serializers.SerializerMethodField()
    error = serializers.SerializerMethodField()

    class Meta:
        model = TryOnSession
        fields = ["id", "status", "stage", "progress", "error", "product", "product_name", "person_url", "garment_url", "result_url", "is_saved",
                  "inference_ms", "created_at", "completed_at", "expires_at"]

    def get_product(self, session) -> dict | None:
        p = session.product
        return {"id": p.id, "slug": p.slug, "name": p.name, "price": str(p.price), "available": p.status == "active"} if p else None

    def _image(self, session, kind):
        return next((i for i in session.images.all() if i.kind == kind), None)

    def get_person_url(self, session) -> str | None:
        image = self._image(session, "person")
        return self.context["urls"].get(image.storage_path) if image else None

    def get_garment_url(self, session) -> str | None:
        image = self._image(session, "garment")
        return storage.public_url(image.storage_path) if image else None

    def get_result_url(self, session) -> str | None:
        return self.context["urls"].get(session.result.storage_path) if hasattr(session, "result") else None

    def get_error(self, session) -> dict | None:
        return {"code": session.error_code, "message": session.error_message} if session.error_code else None


def present(sessions):
    """Serialize sessions, signing all their private photos with at most two storage requests."""
    people = [i.storage_path for s in sessions for i in s.images.all() if i.kind == "person"]
    results = [s.result.storage_path for s in sessions if hasattr(s, "result")]
    urls = storage.signed_urls(storage.CUSTOMER_UPLOADS, people) | storage.signed_urls(storage.TRYON_RESULTS, results)
    return TryOnSerializer(sessions, many=True, context={"urls": urls}).data


class StartSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    color_id = serializers.UUIDField(required=False, allow_null=True)
    photo = serializers.FileField(required=False)
    previous_id = serializers.UUIDField(required=False, help_text="Use the photo of this earlier try-on instead of uploading one")

    def validate(self, data):
        if bool(data.get("photo")) == bool(data.get("previous_id")):
            raise serializers.ValidationError({"photo": "Choose a photo."})
        return data
