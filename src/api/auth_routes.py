import io
import json
from fastapi import APIRouter, HTTPException, Form, Header, Query, Depends, Request, UploadFile, File
from fastapi.responses import StreamingResponse
from src.schemas.auth_schema import (
    CadastroSchema,
    LoginSchema,
    UserResponseSchema,
    UserUpdateSchema,
    UserAprovadorSchema,
)
from src.services.auth_service import auth_service
from typing import Dict, Any, List
from uuid import UUID

router = APIRouter(prefix="/auth", tags=["Auth"])


# Dependência para verificar se o usuário é admin
async def get_current_admin_user(authorization: str = Header(...)):
    user_info = await auth_service.me(authorization)
    if not user_info or not user_info.get("admin"):
        raise HTTPException(status_code=401, detail="Usuário não autorizado")
    return user_info

# Dependência para obter o usuário autenticado (não necessariamente admin)
async def get_current_user(authorization: str = Header(...)):
    user_info = await auth_service.me(authorization)
    if not user_info:
        raise HTTPException(status_code=401, detail="Credenciais inválidas")
    return user_info


@router.post("/cadastro", status_code=201)
async def cadastro(payload: CadastroSchema):
    try:
        result = await auth_service.cadastrar(payload)
        return result
    except Exception as e:
        if "E-mail já cadastrado" in str(e):
            raise HTTPException(status_code=409, detail=str(e))
        if "senhas" in str(e):
            raise HTTPException(status_code=400, detail=str(e))
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/validar_codigo")
async def validar_codigo(codigo: str = Form(...)):
    try:
        result = await auth_service.validar_codigo(codigo)
        return result
    except Exception as e:
        if "expirado" in str(e):
            raise HTTPException(status_code=400, detail=str(e))
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reenviar_codigo")
async def reenviar_codigo(email: str = Form(...)):
    try:
        return await auth_service.reenviar_codigo(email)

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/solicitar_reset")
async def solicitar_reset(email: str = Form(...)):
    try:
        return await auth_service.solicitar_reset(email)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/redefinir_senha")
async def redefinir_senha(
    token: str = Form(...), senha: str = Form(...), confirmar_senha: str = Form(...)
):
    try:
        return await auth_service.redefinir_senha(token, senha, confirmar_senha)
    except Exception as e:
        if "idênticas" in str(e):
            raise HTTPException(status_code=400, detail=str(e))
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/login")
async def login(data: LoginSchema):
    try:
        result = await auth_service.login(data.email, data.senha)
        return result
    except Exception:
        raise HTTPException(status_code=401, detail="Credenciais inválidas")


@router.get("/me")
async def me(authorization: str = Header(...)):
    try:
        return await auth_service.me(authorization)
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.get("/usuarios", response_model=Dict[str, Any])
async def get_all_users_endpoint(
    request: Request,
    page: int = Query(1, ge=1),
    per_page: int = Query(10, ge=1, le=100),
    admin_user: dict = Depends(get_current_admin_user),
):
    # Extrai todos os parâmetros de query da request
    all_query_params = dict(request.query_params)

    # Remove os parâmetros de paginação para deixar apenas os filtros
    filters = {
        k: v for k, v in all_query_params.items() if k not in ["page", "per_page"]
    }

    result = await auth_service.get_all_users(page, per_page, filters)

    if result is None:
        raise HTTPException(status_code=204, detail="Nenhum registro encontrado")
    return result


@router.get("/usuarios/exportar-csv")
async def exportar_usuarios_csv_endpoint(
    admin_user: dict = Depends(get_current_admin_user),
):
    """
    Exporta todos os usuários da plataforma em formato CSV.
    Sem filtros — sempre retorna todos os registros.
    Requer autenticação admin.
    """
    csv_content = await auth_service.exportar_usuarios_csv()

    if csv_content is None:
        raise HTTPException(status_code=204, detail="Nenhum registro encontrado.")

    return StreamingResponse(
        io.StringIO(csv_content),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=usuarios.csv"
        }
    )


@router.get("/usuario/{user_id}", response_model=UserResponseSchema)
async def get_user_by_id_endpoint(
    user_id: UUID, admin_user: dict = Depends(get_current_admin_user)
):
    user = await auth_service.get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=204, detail="Nenhum registro encontrado")
    return user


@router.put("/usuario/{user_id}")
async def update_user_endpoint(
    user_id: UUID,
    data: str = Form(...),
    foto: UploadFile | None = File(None),
    current_user: dict = Depends(get_current_user),
):
    admin = bool(current_user.get("admin"))
    if not admin and str(user_id) != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="Você só pode alterar o próprio perfil")

    try:
        parsed_data = UserUpdateSchema(**json.loads(data))

        await auth_service.update_user_data(
            user_id=user_id,
            user_data=parsed_data,
            foto=foto,
            admin=admin,
        )

        return {"message": "Usuário Atualizado."}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/usuario/{user_id}")
async def delete_user_endpoint(
    user_id: UUID, admin_user: dict = Depends(get_current_admin_user)
):
    try:
        await auth_service.delete_user_by_id(user_id)
        return {"message": "Usuário Excluído."}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/usuarios/aprovadores", response_model=List[UserAprovadorSchema])
async def get_aprovadores_endpoint(
    current_user: dict = Depends(get_current_user) # Usa a nova dependência
):
    """
    Retorna usuários da plataforma para serem opções do select de aprovadores,
    excluindo o próprio usuário que fez a requisição.
    """
    aprovadores = await auth_service.get_aprovadores(current_user["id"])
    if not aprovadores:
        raise HTTPException(status_code=204, detail="Nenhum usuário encontrado")
    return aprovadores