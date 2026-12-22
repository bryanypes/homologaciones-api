import logging
import secrets

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import settings
from app.core.database import Base
from app.core.security import verify_password
from app.core.seed import crear_usuario_inicial
from app.models.usuario import Rol, Usuario


@pytest.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session
    await engine.dispose()


def _definir_claves(monkeypatch, admin, vicerrector):
    monkeypatch.setattr(settings, "SEED_ADMIN_PASSWORD", admin)
    monkeypatch.setattr(settings, "SEED_VICERRECTOR_PASSWORD", vicerrector)


async def _usuarios(db) -> dict:
    return {u.rol: u for u in (await db.execute(select(Usuario))).scalars()}


async def test_crea_los_usuarios_con_las_claves_del_entorno(db, monkeypatch):
    admin, vicerrector = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
    _definir_claves(monkeypatch, admin, vicerrector)

    await crear_usuario_inicial(db)

    usuarios = await _usuarios(db)
    assert set(usuarios) == {Rol.ADMIN, Rol.VICERRECTOR}
    assert verify_password(admin, usuarios[Rol.ADMIN].password_hash)
    assert verify_password(vicerrector, usuarios[Rol.VICERRECTOR].password_hash)


@pytest.mark.parametrize("vacia", [None, ""])
async def test_sin_clave_no_crea_el_usuario_y_avisa(db, monkeypatch, caplog, vacia):
    clave = secrets.token_urlsafe(16)
    _definir_claves(monkeypatch, vacia, clave)

    with caplog.at_level(logging.WARNING):
        await crear_usuario_inicial(db)

    assert set(await _usuarios(db)) == {Rol.VICERRECTOR}
    assert "SEED_ADMIN_PASSWORD" in caplog.text
    assert clave not in caplog.text


async def test_no_cambia_la_clave_de_un_usuario_existente(db, monkeypatch):
    original = secrets.token_urlsafe(16)
    _definir_claves(monkeypatch, original, original)
    await crear_usuario_inicial(db)

    _definir_claves(monkeypatch, secrets.token_urlsafe(16), None)
    await crear_usuario_inicial(db)

    usuarios = await _usuarios(db)
    assert len(usuarios) == 2
    assert verify_password(original, usuarios[Rol.ADMIN].password_hash)
