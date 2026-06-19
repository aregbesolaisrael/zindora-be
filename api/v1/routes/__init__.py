"""
Routes Registration
File: api/v1/routes/__init__.py
"""

from fastapi import APIRouter

from api.v1.routes.auth_route import auth
from api.v1.routes.users_route import users
from api.v1.routes.vendor_route import vendor
from api.v1.routes.admin_route import admin
from api.v1.routes.listings_route import listings
from api.v1.routes.categories_route import categories
from api.v1.routes.vendors_route import vendors
from api.v1.routes.chat_route import chat


api_version_one = APIRouter(prefix="/api/v1")

api_version_one.include_router(auth)
api_version_one.include_router(users)
api_version_one.include_router(vendor)
api_version_one.include_router(admin)
api_version_one.include_router(listings)
api_version_one.include_router(categories)
api_version_one.include_router(vendors)
api_version_one.include_router(chat)
