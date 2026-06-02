"""
Vendor Verification Video Model
File: api/v1/models/verification_video.py

Stores normalised YouTube video metadata for verification applications.
Embed and canonical URLs are always derived from the extracted video_id —
raw frontend input is never stored as embed_url.
"""

import enum
from sqlalchemy import Column, String, Boolean, Integer, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class VideoReviewStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class VendorVerificationVideo(BaseTableModel):
    __tablename__ = "vendor_verification_videos"

    application_id = Column(
        String,
        ForeignKey("vendor_verification_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    vendor_id = Column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Original URL as submitted
    original_url = Column(String, nullable=False)

    # Derived / normalised — never from raw frontend embed input
    video_id = Column(String, nullable=False)           # 11-char YouTube ID
    canonical_url = Column(String, nullable=False)      # https://www.youtube.com/watch?v=ID
    embed_url = Column(String, nullable=False)          # https://www.youtube.com/embed/ID
    thumbnail_url = Column(String, nullable=True)       # https://img.youtube.com/vi/ID/hqdefault.jpg

    platform = Column(String, default="youtube", nullable=False)

    # Optional enrichment (can be fetched later via YouTube Data API)
    title = Column(String, nullable=True)

    # Ordering and primary designation
    display_order = Column(Integer, default=0, nullable=False)
    is_primary = Column(Boolean, default=False, nullable=False)

    # Review / visibility
    review_status = Column(
        SAEnum(VideoReviewStatus, name="videoreviewstatus", create_type=True),
        nullable=False,
        default=VideoReviewStatus.pending,
    )
    # Becomes True only when application is approved by admin
    is_visible = Column(Boolean, default=False, nullable=False)

    # Relationships
    application = relationship("VendorVerificationApplication", back_populates="videos")
    vendor = relationship("User", foreign_keys=[vendor_id])
