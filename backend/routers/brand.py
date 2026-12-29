"""Brand Management and Business Profile CRUD endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend.models.tables import BrandSetting, Business

router = APIRouter(prefix="/api/v1/brands", tags=["brand-management"])


class BusinessCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    industry: str = ""
    contact_email: str = ""
    contact_phone: str = ""
    website: str = ""
    address: str = ""
    target_customers: str = ""
    preferred_languages: list[str] = Field(default_factory=lambda: ["Taglish", "English", "Filipino"])
    brand_colors: dict[str, str] = Field(
        default_factory=lambda: {"primary": "#1E3A8A", "secondary": "#F59E0B", "accent": "#10B981"}
    )
    typography: dict[str, str] = Field(default_factory=lambda: {"heading": "Inter", "body": "Inter"})
    brand_voice: str = "Friendly, clear, trustworthy, and locally relevant"
    marketing_guidelines: str = ""
    services_catalog: list[dict[str, Any]] = Field(default_factory=list)
    product_catalog: list[dict[str, Any]] = Field(default_factory=list)
    active_promotions: list[dict[str, Any]] = Field(default_factory=list)
    logo_path: str = ""


class BusinessUpdateRequest(BaseModel):
    name: str | None = None
    industry: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    website: str | None = None
    address: str | None = None
    target_customers: str | None = None
    preferred_languages: list[str] | None = None
    is_active: bool | None = None
    brand_colors: dict[str, str] | None = None
    typography: dict[str, str] | None = None
    brand_voice: str | None = None
    marketing_guidelines: str | None = None
    services_catalog: list[dict[str, Any]] | None = None
    product_catalog: list[dict[str, Any]] | None = None
    active_promotions: list[dict[str, Any]] | None = None
    logo_path: str | None = None


def _serialize_business(biz: Business, brand: BrandSetting | None) -> dict[str, Any]:
    return {
        "id": biz.id,
        "name": biz.name,
        "industry": biz.industry,
        "contact_email": biz.contact_email,
        "contact_phone": biz.contact_phone,
        "website": biz.website,
        "address": biz.address,
        "target_customers": biz.target_customers,
        "preferred_languages": biz.preferred_languages or [],
        "is_active": biz.is_active,
        "brand": {
            "logo_path": brand.logo_path if brand else "",
            "brand_colors": brand.brand_colors if brand else {"primary": "#1E3A8A", "secondary": "#F59E0B", "accent": "#10B981"},
            "typography": brand.typography if brand else {"heading": "Inter", "body": "Inter"},
            "brand_voice": brand.brand_voice if brand else "",
            "marketing_guidelines": brand.marketing_guidelines if brand else "",
            "services_catalog": brand.services_catalog if brand else [],
            "product_catalog": brand.product_catalog if brand else [],
            "active_promotions": brand.active_promotions if brand else [],
        },
    }


@router.get("")
def list_businesses(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        businesses = session.scalars(select(Business).order_by(Business.created_at.desc())).all()
        items = []
        for biz in businesses:
            brand = session.scalars(select(BrandSetting).where(BrandSetting.business_id == biz.id)).first()
            items.append(_serialize_business(biz, brand))
        return {"businesses": items}


@router.post("")
def create_business(payload: BusinessCreateRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        biz = Business(
            name=payload.name.strip(),
            industry=payload.industry.strip(),
            contact_email=payload.contact_email.strip(),
            contact_phone=payload.contact_phone.strip(),
            website=payload.website.strip(),
            address=payload.address.strip(),
            target_customers=payload.target_customers.strip(),
            preferred_languages=payload.preferred_languages,
            is_active=True,
        )
        session.add(biz)
        session.flush()

        brand = BrandSetting(
            business_id=biz.id,
            logo_path=payload.logo_path,
            brand_colors=payload.brand_colors,
            typography=payload.typography,
            brand_voice=payload.brand_voice,
            marketing_guidelines=payload.marketing_guidelines,
            services_catalog=payload.services_catalog,
            product_catalog=payload.product_catalog,
            active_promotions=payload.active_promotions,
        )
        session.add(brand)
        session.commit()
        return _serialize_business(biz, brand)


@router.put("/{business_id}")
def update_business(business_id: str, payload: BusinessUpdateRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    with db_manager.SessionLocal() as session:
        biz = session.scalars(select(Business).where(Business.id == business_id)).first()
        if not biz:
            raise HTTPException(status_code=404, detail=f"Business '{business_id}' not found.")

        brand = session.scalars(select(BrandSetting).where(BrandSetting.business_id == biz.id)).first()
        if not brand:
            brand = BrandSetting(business_id=biz.id)
            session.add(brand)

        biz_fields = {
            "name",
            "industry",
            "contact_email",
            "contact_phone",
            "website",
            "address",
            "target_customers",
            "preferred_languages",
            "is_active",
        }
        brand_fields = {
            "logo_path",
            "brand_colors",
            "typography",
            "brand_voice",
            "marketing_guidelines",
            "services_catalog",
            "product_catalog",
            "active_promotions",
        }
        for key, val in payload.model_dump(exclude_none=True).items():
            if key in biz_fields:
                setattr(biz, key, val)
            elif key in brand_fields:
                setattr(brand, key, val)

        session.commit()
        return _serialize_business(biz, brand)
