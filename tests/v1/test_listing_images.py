from decimal import Decimal

from main import app
from api.utils.jwt_handler import get_current_active_user
from api.v1.models.listing import Listing, ListingCondition, ListingStatus
from api.v1.models.user import User, UserType, SystemRole


def seed_seller_and_listing(session, *, status=ListingStatus.draft, is_public=False):
    user = User(
        email="seller@example.com",
        full_name="Test Seller",
        hashed_password="hashed-password",
        is_active=True,
        is_verified=True,
        user_type=UserType.seller,
        system_role=SystemRole.user,
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    listing = Listing(
        vendor_id=user.id,
        title="Test Listing",
        slug="test-listing",
        description="A test listing",
        price=Decimal("1200.00"),
        currency="NGN",
        condition=ListingCondition.new,
        quantity=3,
        state="Lagos",
        city="Ikeja",
        lga="Ikeja",
        address_visible=False,
        status=status,
        is_public=is_public,
    )
    session.add(listing)
    session.commit()
    session.refresh(listing)
    return user, listing


def test_listing_image_lifecycle(client, session, tmp_path, monkeypatch):
    monkeypatch.setattr("api.utils.files.LOCAL_MEDIA_DIR", tmp_path / "media", raising=False)
    user, listing = seed_seller_and_listing(session)

    unauth = client.post(
        f"/api/v1/listings/{listing.id}/images/attach",
        json={"image_urls": ["https://cdn.example.com/one.jpg"]},
    )
    assert unauth.status_code in (401, 403)

    app.dependency_overrides[get_current_active_user] = lambda: user
    try:
        attach_response = client.post(
            f"/api/v1/listings/{listing.id}/images/attach",
            json={
                "image_urls": [
                    "https://cdn.example.com/one.jpg",
                    "https://cdn.example.com/two.jpg",
                ]
            },
        )
        assert attach_response.status_code == 201
        images = attach_response.json()["data"]["images"]
        assert len(images) == 2
        assert images[0]["is_primary"] is True

        upload_response = client.post(
            f"/api/v1/listings/{listing.id}/images",
            files=[("files", ("extra.jpg", b"extra-bytes", "image/jpeg"))],
        )
        assert upload_response.status_code == 201
        images = upload_response.json()["data"]["images"]
        assert len(images) == 3

        bad_reorder = client.patch(
            f"/api/v1/listings/{listing.id}/images/reorder",
            json={"image_ids": [images[0]["id"]]},
        )
        assert bad_reorder.status_code == 400

        reordered_ids = [images[2]["id"], images[0]["id"], images[1]["id"]]
        reorder_response = client.patch(
            f"/api/v1/listings/{listing.id}/images/reorder",
            json={"image_ids": reordered_ids},
        )
        assert reorder_response.status_code == 200
        reordered = reorder_response.json()["data"]["images"]
        assert [image["id"] for image in reordered] == reordered_ids

        primary_response = client.patch(
            f"/api/v1/listings/{listing.id}/images/{reordered_ids[-1]}/primary"
        )
        assert primary_response.status_code == 200
        primary_images = primary_response.json()["data"]["images"]
        assert primary_images[0]["id"] == reordered_ids[-1]
        assert primary_images[0]["is_primary"] is True

        delete_response = client.delete(
            f"/api/v1/listings/{listing.id}/images/{reordered_ids[1]}"
        )
        assert delete_response.status_code == 200
        remaining_images = delete_response.json()["data"]["images"]
        assert len(remaining_images) == 2

        session.refresh(listing)
        listing.status = ListingStatus.active
        listing.is_public = True
        session.commit()

        public_response = client.get(f"/api/v1/listings/{listing.id}/images")
        assert public_response.status_code == 200
        assert len(public_response.json()["data"]["images"]) == 2
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)


def test_listing_status_transitions(client, session):
    user, listing = seed_seller_and_listing(session)

    app.dependency_overrides[get_current_active_user] = lambda: user
    try:
        pause_on_draft = client.post(f"/api/v1/listings/{listing.id}/pause")
        assert pause_on_draft.status_code == 409

        publish_response = client.post(f"/api/v1/listings/{listing.id}/publish")
        assert publish_response.status_code == 200
        assert publish_response.json()["data"]["status"] == "active"

        pause_response = client.post(f"/api/v1/listings/{listing.id}/pause")
        assert pause_response.status_code == 200
        assert pause_response.json()["data"]["status"] == "paused"

        resume_response = client.post(f"/api/v1/listings/{listing.id}/resume")
        assert resume_response.status_code == 200
        assert resume_response.json()["data"]["status"] == "active"

        sold_response = client.post(f"/api/v1/listings/{listing.id}/mark-sold")
        assert sold_response.status_code == 200
        assert sold_response.json()["data"]["status"] == "sold"

        public_listing = client.get(f"/api/v1/listings/{listing.id}")
        assert public_listing.status_code == 404
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)


def test_admin_can_feature_and_unfeature_listing(client, session):
    admin_user = User(
        email="admin@example.com",
        full_name="Test Admin",
        hashed_password="hashed-password",
        is_active=True,
        is_verified=True,
        user_type=UserType.buyer,
        system_role=SystemRole.admin,
    )
    session.add(admin_user)
    session.commit()
    session.refresh(admin_user)

    _, listing = seed_seller_and_listing(
        session, status=ListingStatus.active, is_public=True
    )

    app.dependency_overrides[get_current_active_user] = lambda: admin_user
    try:
        feature_response = client.post(f"/api/v1/admin/listings/{listing.id}/feature")
        assert feature_response.status_code == 200
        assert feature_response.json()["data"]["is_featured"] is True

        featured_listings = client.get("/api/v1/listings/featured")
        assert featured_listings.status_code == 200
        assert any(
            item["id"] == listing.id
            for item in featured_listings.json()["data"]["items"]
        )

        unfeature_response = client.delete(f"/api/v1/admin/listings/{listing.id}/feature")
        assert unfeature_response.status_code == 200
        assert unfeature_response.json()["data"]["is_featured"] is False
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)


def test_listing_creation_defaults_to_active(client, session):
    user = User(
        email="vendor_create@example.com",
        full_name="Create Vendor",
        hashed_password="hashed",
        is_active=True,
        is_verified=True,
        user_type=UserType.seller,
        system_role=SystemRole.user,
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    app.dependency_overrides[get_current_active_user] = lambda: user
    try:
        response = client.post(
            "/api/v1/listings",
            json={
                "title": "Default Active Listing",
                "price": "5000.00",
                "condition": "new",
                "category_id": None,
                "state": "Lagos",
                "city": "Ikeja",
            },
        )
        assert response.status_code == 201
        data = response.json()["data"]
        assert data["status"] == "active"
        assert data["is_public"] is True
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)


def test_admin_can_edit_listing(client, session):
    admin_user = User(
        email="admin_edit@example.com",
        full_name="Test Admin",
        hashed_password="hashed",
        is_active=True,
        is_verified=True,
        user_type=UserType.buyer,
        system_role=SystemRole.admin,
    )
    session.add(admin_user)
    session.commit()
    session.refresh(admin_user)

    _, listing = seed_seller_and_listing(session, status=ListingStatus.active, is_public=True)

    app.dependency_overrides[get_current_active_user] = lambda: admin_user
    try:
        response = client.patch(
            f"/api/v1/admin/listings/{listing.id}",
            json={
                "title": "Admin Updated Title",
                "price": "999.99",
            },
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["title"] == "Admin Updated Title"
        assert Decimal(str(data["price"])) == Decimal("999.99")

        # Verify audit log entry
        from api.v1.models.admin_audit_log import AdminAuditLog
        audit_log = session.query(AdminAuditLog).filter(AdminAuditLog.target_id == listing.id).first()
        assert audit_log is not None
        assert audit_log.action == "listing.update"
        assert audit_log.actor_id == admin_user.id
        assert "title" in audit_log.metadata_["changes"]
        assert "price" in audit_log.metadata_["changes"]
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)


def test_category_validation_on_create_and_update(client, session):
    user = User(
        email="category_val@example.com",
        full_name="Category Val Vendor",
        hashed_password="hashed",
        is_active=True,
        is_verified=True,
        user_type=UserType.seller,
        system_role=SystemRole.user,
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    app.dependency_overrides[get_current_active_user] = lambda: user
    try:
        # 1. Create listing with non-existent category_id -> expect 400
        response = client.post(
            "/api/v1/listings",
            json={
                "title": "Invalid Category Listing",
                "price": "100.00",
                "condition": "new",
                "category_id": "non_existent_category_uuid",
            },
        )
        assert response.status_code == 400
        assert "Category not found" in response.json()["message"]

        # 2. Update existing listing with non-existent category_id -> expect 400
        owner, listing = seed_seller_and_listing(session, status=ListingStatus.active, is_public=True)
        app.dependency_overrides[get_current_active_user] = lambda: owner
        response_update = client.patch(
            f"/api/v1/listings/{listing.id}",
            json={
                "category_id": "another_non_existent_uuid",
            },
        )
        assert response_update.status_code == 400
        assert "Category not found" in response_update.json()["message"]
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)


def test_get_public_storefront_lazy_creates_profile(client, session):
    user = User(
        email="lazy_vendor@example.com",
        full_name="Lazy Vendor",
        hashed_password="hashed",
        is_active=True,
        is_verified=True,
        user_type=UserType.seller,
        system_role=SystemRole.user,
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    response = client.get(f"/api/v1/vendors/{user.id}")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["display_name"] == "Lazy Vendor"
    assert data["listing_count"] == 0
