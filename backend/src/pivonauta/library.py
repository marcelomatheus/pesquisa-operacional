"""Authenticated library API: per-user ownership, ACLs, optimistic revisions."""
from __future__ import annotations

import re
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import Principal, current_user
from .database import ModelRecord, ShareRecord, UserRecord, db_session, new_uuid, utcnow
from .schemas import LinearProgramIn

router = APIRouter(prefix="/api/v1", tags=["library"])
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

class ModelWrite(StrictRequest):
    model: dict
    source_id: str | None = Field(default=None, max_length=120)

class ShareWrite(StrictRequest):
    email: str = Field(min_length=3, max_length=320)
    permission: Literal["view", "edit"] = "view"

class SharePatch(StrictRequest):
    permission: Literal["view", "edit"]

def identity(db: Session, principal: Principal) -> UserRecord:
    user = db.scalar(select(UserRecord).where(UserRecord.issuer == principal.issuer,
                                               UserRecord.subject == principal.sub))
    if user is None:
        raise HTTPException(403, "Complete o primeiro acesso à sua conta antes de usar a biblioteca")
    return user

def verified_email(raw: str) -> str:
    value = raw.strip().casefold()
    if not EMAIL.fullmatch(value):
        raise HTTPException(422, "E-mail inválido")
    return value

def normalized_model(raw: dict) -> dict:
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise HTTPException(422, "A biblioteca aceita modelos JSON schema_version 1")
    try:
        variables = raw["variables"]
        constraints = raw["constraints"]
        payload = {
            "name": raw.get("name"), "sense": raw.get("sense"),
            "objective": raw.get("objective"),
            "variables": [{k: item[k] for k in ("id", "domain", "lower_bound", "upper_bound") if k in item}
                          for item in variables],
            "constraints": [{k: item[k] for k in ("id", "coefficients", "operator", "rhs") if k in item}
                            for item in constraints],
        }
        LinearProgramIn.model_validate(payload)
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        raise HTTPException(422, "Formulação matemática inválida") from exc
    # Preserve frontend presentation fields; enforce a bounded JSON payload.
    import json
    if len(json.dumps(raw, ensure_ascii=False, allow_nan=False).encode("utf-8")) > 80000:
        raise HTTPException(413, "Modelo excede limite de 80KB")
    return raw

def permission(db: Session, model: ModelRecord, user: UserRecord) -> str | None:
    if model.owner_id == user.id:
        return "owner"
    return db.scalar(select(ShareRecord.permission).where(ShareRecord.model_id == model.id,
                                                           ShareRecord.recipient_id == user.id))

def accessible(db: Session, id: str, user: UserRecord, *, write: bool = False, owner: bool = False) -> tuple[ModelRecord, str]:
    model = db.get(ModelRecord, id)
    if not model or model.deleted_at:
        raise HTTPException(404, "Modelo não encontrado")
    acl = permission(db, model, user)
    if not acl:
        raise HTTPException(404, "Modelo não encontrado")
    if owner and acl != "owner":
        raise HTTPException(403, "Somente o proprietário pode executar esta ação")
    if write and acl not in ("owner", "edit"):
        raise HTTPException(403, "Modelo compartilhado somente para leitura")
    return model, acl

def describe(model: ModelRecord, acl: str) -> dict:
    return {
        "id": model.id, "owner_id": model.owner_id, "model": model.payload,
        "revision": model.revision, "permission": acl,
        "created_at": model.created_at.isoformat(), "updated_at": model.updated_at.isoformat(),
    }

@router.post("/account/bootstrap")
def bootstrap(
    db: Session = Depends(db_session),
    principal: Principal = Depends(current_user),
    authorization: str = Header(...),
):
    # Auth0 /userinfo is authoritative for verified email; never accept client-supplied email.
    try:
        response = httpx.get(principal.issuer + "userinfo",
                             headers={"Authorization": authorization}, timeout=4.0)
        response.raise_for_status()
        profile = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, "Não foi possível consultar o perfil no Auth0") from exc
    if profile.get("sub") != principal.sub:
        raise HTTPException(401, "Perfil e token possuem identidades diferentes")
    email = profile.get("email")
    email = verified_email(email) if profile.get("email_verified") is True and isinstance(email, str) else None
    name = str(profile.get("name") or profile.get("nickname") or "Usuário")[:120]
    user = db.scalar(select(UserRecord).where(UserRecord.issuer == principal.issuer,
                                               UserRecord.subject == principal.sub))
    if user is None:
        user = UserRecord(issuer=principal.issuer, subject=principal.sub, email=email, name=name)
        db.add(user)
    else:
        user.email, user.name = email, name
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "E-mail verificado vinculado a outra identidade") from exc
    db.refresh(user)
    return {"id": user.id, "name": user.name, "email": user.email, "verified": user.email is not None}

@router.get("/library/models")
def list_models(
    scope: Literal["all", "mine", "shared"] = "all",
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    db: Session = Depends(db_session),
    principal: Principal = Depends(current_user),
):
    user = identity(db, principal)
    shared_ids = select(ShareRecord.model_id).where(ShareRecord.recipient_id == user.id)
    allowed = (ModelRecord.owner_id == user.id) if scope == "mine" else (
        ModelRecord.id.in_(shared_ids) if scope == "shared"
        else or_(ModelRecord.owner_id == user.id, ModelRecord.id.in_(shared_ids)))
    stmt = select(ModelRecord).where(ModelRecord.deleted_at.is_(None), allowed)
    if q:
        stmt = stmt.where(ModelRecord.name.ilike("%" + q.replace("%", r"\%").replace("_", r"\_") + "%", escape="\\"))
    models = db.scalars(stmt.order_by(ModelRecord.updated_at.desc(), ModelRecord.id).offset(offset).limit(limit)).all()
    return {"items": [describe(model, permission(db, model, user)) for model in models],
            "limit": limit, "offset": offset, "has_more": len(models) == limit}

@router.post("/library/models", status_code=201)
def create_model(data: ModelWrite, db: Session = Depends(db_session), principal: Principal = Depends(current_user)):
    user = identity(db, principal)
    payload = normalized_model(data.model)
    if data.source_id:
        existing = db.scalar(select(ModelRecord).where(ModelRecord.owner_id == user.id,
                                                      ModelRecord.source_id == data.source_id))
        if existing:
            if existing.deleted_at:
                raise HTTPException(409, "O modelo importado foi excluído anteriormente")
            return describe(existing, "owner")
    model = ModelRecord(owner_id=user.id, name=payload["name"], sense=payload["sense"],
                        schema_version=1, payload=payload, source_id=data.source_id)
    db.add(model)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Modelo já importado") from exc
    db.refresh(model)
    return describe(model, "owner")

@router.get("/library/models/{id}")
def get_model(id: str, db: Session = Depends(db_session), principal: Principal = Depends(current_user)):
    user = identity(db, principal)
    model, acl = accessible(db, id, user)
    return describe(model, acl)

@router.put("/library/models/{id}")
def update_model(
    id: str, data: ModelWrite, if_match: str = Header(..., alias="If-Match"),
    db: Session = Depends(db_session), principal: Principal = Depends(current_user),
):
    user = identity(db, principal)
    model, _ = accessible(db, id, user, write=True)
    try:
        expected = int(if_match.strip('"'))
    except ValueError as exc:
        raise HTTPException(400, "If-Match deve informar a revisão") from exc
    payload = normalized_model(data.model)
    if expected < 1:
        raise HTTPException(400, "Revisão inválida")
    result = db.execute(update(ModelRecord).where(
        ModelRecord.id == model.id, ModelRecord.revision == expected,
        ModelRecord.deleted_at.is_(None)).values(
            name=payload["name"], sense=payload["sense"], payload=payload,
            revision=ModelRecord.revision + 1, updated_at=utcnow()))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(412, "Modelo alterado em outra sessão; recarregue antes de salvar")
    db.commit()
    db.expire_all()
    return describe(db.get(ModelRecord, id), permission(db, model, user))

@router.delete("/library/models/{id}", status_code=204)
def delete_model(id: str, db: Session = Depends(db_session), principal: Principal = Depends(current_user)):
    user = identity(db, principal)
    model, _ = accessible(db, id, user, owner=True)
    model.deleted_at = utcnow()
    db.execute(ShareRecord.__table__.delete().where(ShareRecord.model_id == id))
    db.commit()

@router.post("/library/models/{id}/copies", status_code=201)
def copy_model(id: str, db: Session = Depends(db_session), principal: Principal = Depends(current_user)):
    user = identity(db, principal)
    original, _ = accessible(db, id, user)
    payload = {**original.payload, "id": "model-" + new_uuid(), "name": original.name + " (cópia)"}
    model = ModelRecord(owner_id=user.id, name=payload["name"], sense=original.sense, payload=payload)
    db.add(model)
    db.commit()
    db.refresh(model)
    return describe(model, "owner")

@router.get("/library/models/{id}/shares")
def list_shares(id: str, db: Session = Depends(db_session), principal: Principal = Depends(current_user)):
    user = identity(db, principal)
    accessible(db, id, user, owner=True)
    stmt = select(ShareRecord, UserRecord).join(UserRecord, ShareRecord.recipient_id == UserRecord.id).where(ShareRecord.model_id == id)
    return {"items": [{"user_id": target.id, "email": target.email, "name": target.name,
                       "permission": share.permission} for share, target in db.execute(stmt).all()]}

@router.post("/library/models/{id}/shares", status_code=201)
def add_share(id: str, data: ShareWrite, db: Session = Depends(db_session), principal: Principal = Depends(current_user)):
    user = identity(db, principal)
    accessible(db, id, user, owner=True)
    target = db.scalar(select(UserRecord).where(UserRecord.email == verified_email(data.email)))
    if not target:
        raise HTTPException(404, "Destinatário precisa ter conta cadastrada e e-mail verificado")
    if target.id == user.id:
        raise HTTPException(409, "O proprietário já possui acesso")
    existing = db.get(ShareRecord, (id, target.id))
    if existing:
        raise HTTPException(409, "Compartilhamento já existente")
    db.add(ShareRecord(model_id=id, recipient_id=target.id, permission=data.permission))
    db.commit()
    return {"user_id": target.id, "permission": data.permission}

@router.patch("/library/models/{id}/shares/{recipient_id}")
def modify_share(id: str, recipient_id: str, data: SharePatch,
                 db: Session = Depends(db_session), principal: Principal = Depends(current_user)):
    user = identity(db, principal)
    accessible(db, id, user, owner=True)
    share = db.get(ShareRecord, (id, recipient_id))
    if not share:
        raise HTTPException(404, "Compartilhamento não encontrado")
    share.permission = data.permission
    db.commit()
    return {"user_id": recipient_id, "permission": data.permission}

@router.delete("/library/models/{id}/shares/{recipient_id}", status_code=204)
def remove_share(id: str, recipient_id: str, db: Session = Depends(db_session),
                 principal: Principal = Depends(current_user)):
    user = identity(db, principal)
    accessible(db, id, user, owner=True)
    share = db.get(ShareRecord, (id, recipient_id))
    if not share:
        raise HTTPException(404, "Compartilhamento não encontrado")
    db.delete(share)
    db.commit()
