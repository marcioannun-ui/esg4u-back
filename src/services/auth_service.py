import uuid
import secrets
import asyncio
import re
import csv
import io
from math import ceil
from datetime import datetime, timedelta, timezone
from fastapi import UploadFile
from uuid import UUID
from typing import List

from sqlalchemy.exc import IntegrityError

from src.core.config import settings
from src.core.security import (
    TAMANHO_MAXIMO_SENHA, conferir_senha, criar_token, gerar_hash, ler_token, versao_senha,
)
from src.core.uploads import ler_imagem
from src.repository.user_repository import user_repository
from src.services.email_service import email_service
from src.schemas.auth_schema import UserResponseSchema, UserUpdateSchema, UserAprovadorSchema
from src.services.convites_service import convites_service


class AuthService:
    def gerar_codigo(self) -> str:
        return str(secrets.randbelow(900000) + 100000)

    async def cadastrar(self, data):
        nome = data.nome
        email = data.email
        estado = data.estado
        cidade = data.cidade
        senha = data.senha
        confirmar = data.confirmar_senha

        # Validação básica
        if not nome or not email or not senha:
            raise Exception("Campos obrigatórios não preenchidos")

        if senha != confirmar:
            raise Exception("As senhas precisam ser idênticas")
        
        if len(senha) < 8:
            raise Exception("Senha deve ter no mínimo 8 caracteres")

        if not re.search(r"[A-Z]", senha):
            raise Exception("Senha deve ter letra maiúscula")

        if not re.search(r"[a-z]", senha):
            raise Exception("Senha deve ter letra minúscula")

        if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", senha):
            raise Exception("Senha deve ter caractere especial")

        if len(senha.encode()) > TAMANHO_MAXIMO_SENHA:
            raise Exception("Senha longa demais")

        # Verificar se já existe no banco
        existente = await user_repository.find_by_email(email)
        if existente.status_code == 200 and len(existente.json()) > 0:
            raise Exception("E-mail já cadastrado")

        user_id = str(uuid.uuid4())

        # Criar perfil e credenciais
        try:
            await user_repository.create_user(
                {"id": user_id, "nome": nome, "email": email, "estado": estado, "cidade": cidade}
            )
        except IntegrityError:
            raise Exception("E-mail já cadastrado")

        await user_repository.create_credential(user_id, email, gerar_hash(senha))

        # Verificar e atualizar convites
        await convites_service.atualizar_status_convite_por_email(email, "Convertido")

        # Gerar código de verificação
        codigo = self.gerar_codigo()

        expires_at = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()

        # Salvar token
        await user_repository.create_token(
            {
                "user_id": user_id,
                "tipo": "email_confirmacao",
                "codigo": codigo,
                "expires_at": expires_at,
            }
        )

        # Buscar template de e-mail
        template_data = await user_repository.get_template_by_name("template_email_codigo")
        
        if not template_data or len(template_data) == 0:
            return {"status": 400, "erro": "Template de email de convite não encontrado"}

        template = template_data[0].get("conteudo", "")

        # Substituir código no template
        html = template.replace("{{CODIGO_DE_CONFIRMACAO}}", codigo)

        # Envio de e-mail (não bloqueante)
        asyncio.create_task(
            asyncio.to_thread(
                email_service.send_email, email, "Código de verificação", html
            )
        )

        return {"sucesso": "Usuário criado com sucesso"}

    async def validar_codigo(self, codigo: str):
        if not codigo:
            raise Exception("Código inválido")

        response = await user_repository.get_token_by_codigo(codigo)

        if response.status_code != 200 or len(response.json()) == 0:
            raise Exception("Código inválido")

        token = response.json()[0]

        user_id = token["user_id"]
        expires_at = token["expires_at"]
        token_id = token["id"]

        # Expiração
        if datetime.now(timezone.utc) > datetime.fromisoformat(expires_at):
            await user_repository.delete_user(user_id)

            raise Exception("Código expirado")

        # Marcar como usado
        await user_repository.mark_token_used(token_id)

        # Confirmar email
        await user_repository.update_credential(user_id, {"email_confirmado": True})

        # Primeiro administrador: e-mail definido em ADMIN_EMAIL, só depois de confirmado
        credencial = await user_repository.find_credential_by_id(user_id)
        if settings.ADMIN_EMAIL and credencial["email"].lower() == settings.ADMIN_EMAIL:
            await user_repository.update_user(user_id, {"admin": True})

        return {"sucesso": "Código validado com sucesso"}

    async def reenviar_codigo(self, email: str):
        if not email:
            raise Exception("Email obrigatório")

        user_res = await user_repository.find_by_email(email)

        if user_res.status_code != 200 or len(user_res.json()) == 0:
            raise Exception("Usuário não encontrado")

        user = user_res.json()[0]
        user_id = user["id"]

        # Buscar token existente
        token_res = await user_repository.get_token_by_user(
            user_id, "email_confirmacao"
        )

        novo_codigo = self.gerar_codigo()
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()

        if token_res.status_code == 200 and len(token_res.json()) > 0:
            token = token_res.json()[0]

            await user_repository.update_token(token["id"], novo_codigo, expires_at)
        else:
            await user_repository.create_token(
                {
                    "user_id": user_id,
                    "tipo": "email_confirmacao",
                    "codigo": novo_codigo,
                    "expires_at": expires_at,
                }
            )

        # Template
        template_data = await user_repository.get_template_by_name("template_email_codigo")
        
        if not template_data or len(template_data) == 0:
            return {"status": 400, "erro": "Template de email de convite não encontrado"}

        template = template_data[0].get("conteudo", "")

        html = template.replace("{{CODIGO_DE_CONFIRMACAO}}", novo_codigo)

        asyncio.create_task(
            asyncio.to_thread(
                email_service.send_email, email, "Novo código de verificação", html
            )
        )

        return {"sucesso": "E-mail reenviado"}

    async def solicitar_reset(self, email: str):
        if not email:
            raise Exception("Email obrigatório")

        user_res = await user_repository.find_by_email(email)

        # NÃO revelar se existe
        if user_res.status_code != 200 or len(user_res.json()) == 0:
            return {"sucesso": "E-mail Enviado"}

        user = user_res.json()[0]
        user_id = user["id"]

        # Gerar token (UUID)
        token = str(uuid.uuid4())

        expires_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

        # Salvar token
        await user_repository.create_token(
            {
                "user_id": user_id,
                "tipo": "reset_senha",
                "codigo": token,
                "expires_at": expires_at,
            }
        )

        # Buscar template
        template_data = await user_repository.get_template_by_name("template_email_reset_senha")
        
        if not template_data or len(template_data) == 0:
            return {"status": 400, "erro": "Template de email de convite não encontrado"}

        template = template_data[0].get("conteudo", "")

        link = f"{settings.FRONTEND_URL}/autenticacao/redefinir-senha?token={token}"

        html = template.replace("{{LINK_RESET}}", link)

        asyncio.create_task(
            asyncio.to_thread(
                email_service.send_email, email, "Redefinição de senha", html
            )
        )

        return {"sucesso": "E-mail enviado"}

    async def redefinir_senha(self, token: str, senha: str, confirmar: str):
        if not token or not senha:
            raise Exception("Dados inválidos")

        if senha != confirmar:
            raise Exception("As senhas devem ser idênticas")

        if len(senha) < 8:
            raise Exception("Senha deve ter no mínimo 8 caracteres")

        if not re.search(r"[A-Z]", senha):
            raise Exception("Senha deve ter letra maiúscula")

        if not re.search(r"[a-z]", senha):
            raise Exception("Senha deve ter letra minúscula")

        if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", senha):
            raise Exception("Senha deve ter caractere especial")

        if len(senha.encode()) > TAMANHO_MAXIMO_SENHA:
            raise Exception("Senha longa demais")

        # Buscar token
        token_res = await user_repository.get_token_by_valor(token, "reset_senha")

        if token_res.status_code != 200 or len(token_res.json()) == 0:
            raise Exception("Token inválido")

        token_data = token_res.json()[0]

        user_id = token_data["user_id"]
        expires_at = token_data["expires_at"]
        token_id = token_data["id"]

        # Expiração
        if datetime.now(timezone.utc) > datetime.fromisoformat(expires_at):
            await user_repository.mark_token_used(token_id)
            raise Exception("Token expirado")

        await user_repository.update_credential(user_id, {"senha_hash": gerar_hash(senha)})

        # Marcar token como usado
        await user_repository.mark_token_used(token_id)

        return {"sucesso": "Senha redefinida com sucesso"}

    async def login(self, email: str, senha: str):
        if not email or not senha:
            raise Exception("Credenciais inválidas")

        credencial = await user_repository.find_credential_by_email(email)

        # Só entra com senha correta e e-mail confirmado
        if (
            not credencial
            or not conferir_senha(senha, credencial["senha_hash"])
            or not credencial["email_confirmado"]
        ):
            raise Exception("Credenciais inválidas")

        return {"token": criar_token(credencial["user_id"], credencial["senha_hash"])}

    async def me(self, authorization: str):
        # authorization vem como "Bearer <token>"
        if not authorization.startswith("Bearer "):
            raise Exception("Token inválido")

        dados = ler_token(authorization.replace("Bearer ", "").strip())
        if not dados:
            raise Exception("Não autenticado")

        user_id = dados["sub"]
        credencial = await user_repository.find_credential_by_id(user_id)
        if not credencial or versao_senha(credencial["senha_hash"]) != dados["ver"]:
            raise Exception("Não autenticado")

        user_res = await user_repository.find_by_id(user_id)
        if not user_res.json():
            raise Exception("Usuário inválido")

        usuario = user_res.json()[0]

        return {
            "id": usuario["id"],
            "nome": usuario.get("nome"),
            "email": usuario.get("email"),
            "admin": usuario.get("admin", False),
            "status_questionario": usuario.get("status_questionario", "Não Respondido"),
            "score_esg": usuario.get("score_esg", 0),
            "reputacao": usuario.get("reputacao", 0),
            "estado": usuario.get("estado"),
            "cidade": usuario.get("cidade"),
            "grau_escolaridade": usuario.get("grau_escolaridade"),
            "faixa_etaria": usuario.get("faixa_etaria"),
            "situacao_profissional": usuario.get("situacao_profissional"),
            "tipo_moradia": usuario.get("tipo_moradia"),
            "pessoas_familia": usuario.get("pessoas_familia"),
            "foto_perfil": usuario.get("foto_perfil"),
        }

    async def get_all_users(self, page: int, per_page: int, filters: dict):
        """
        Busca usuários com paginação e filtros.
        """

        list_res = await user_repository.list_users_paginated(page, per_page, filters)
        users_data = list_res.json()
        total_records = int(list_res.headers["Content-Range"].split("/")[1])

        # Se não há nenhum registro, retorna 204 conforme especificação
        if total_records == 0:
            return None  # vamos tratar isso no router com 204

        # 3) Calcular paginação
        total_pages = ceil(total_records / per_page) if per_page > 0 else 0

        prox_page = page < total_pages
        prev_page = page > 1

        # 4) Mapear para schema
        users = [UserResponseSchema(**u) for u in users_data]

        return {
            "users": users,
            "registros": total_records,
            "pages": total_pages,
            "page": page,
            "per_page": per_page,
            "prox_page": prox_page,
            "prev_page": prev_page,
        }

    async def get_user_by_id(self, user_id: UUID):
        """
        Busca um usuário pelo ID.
        """
        response = await user_repository.find_by_id(str(user_id))
        if response.status_code == 200 and len(response.json()) > 0:
            return UserResponseSchema(**response.json()[0])
        return "Nenhum registro encontrado"

    async def update_user_data(
        self,
        user_id: UUID,
        user_data: UserUpdateSchema,
        foto: UploadFile | None = None,
        admin: bool = False,
    ):
        """
        Atualiza os dados de um usuário.
        """

        update_dict = user_data.model_dump(exclude_unset=True)

        # Campos calculados pelo sistema ou restritos ao administrador
        if not admin:
            for campo in ("admin", "score_esg", "reputacao", "foto_perfil"):
                update_dict.pop(campo, None)

        # Upload da foto
        if foto:
            foto_bytes = await ler_imagem(foto)
            foto_url = await user_repository.upload_profile_photo(
                file_bytes=foto_bytes,
                content_type=foto.content_type,
            )

            update_dict["foto_perfil"] = foto_url

        if not update_dict:
            raise Exception("Nenhum dado para atualizar.")

        # Troca de e-mail: confere se está livre e atualiza a credencial
        if update_dict.get("email"):
            dono = await user_repository.find_credential_by_email(update_dict["email"])
            if dono and dono["user_id"] != str(user_id):
                raise Exception("E-mail já cadastrado")
            await user_repository.update_credential(str(user_id), {"email": update_dict["email"]})

        # Atualiza tabela usuarios
        db_update_response = await user_repository.update_user(
            str(user_id),
            update_dict,
        )

        if db_update_response.status_code >= 400:
            raise Exception(
                f"Erro ao atualizar usuário no banco de dados: "
                f"{db_update_response.text}"
            )

        return {"message": "Usuário Atualizado."}
    
    async def delete_user_by_id(self, user_id: UUID):
        """
        Apaga o usuário, suas credenciais e registros vinculados.
        """
        await user_repository.delete_user(str(user_id))

        return {"message": "Usuário Excluído."}

    async def exportar_usuarios_csv(self):
        """
        Busca todos os usuários e gera um CSV em memória.
        """
        response = await user_repository.list_all_users_for_export()

        if response.status_code not in (200, 206):
            response.raise_for_status()

        users_data = response.json()

        if not users_data:
            return None

        output = io.StringIO()
        fieldnames = ["id", "nome", "email", "score_esg", "trust_score", "reputacao", "admin"]
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(users_data)
        output.seek(0)

        return output.getvalue()
    
    async def get_aprovadores(self, current_user_id: str) -> List[UserAprovadorSchema]:
        """
        Retorna uma lista de usuários que podem ser aprovadores,
        excluindo o usuário que fez a requisição.
        """
        response = await user_repository.list_all_users_excluding_one(current_user_id)

        if response.status_code not in (200, 206):
            response.raise_for_status()

        users_data = response.json()

        if not users_data:
            return []

        return [UserAprovadorSchema(**user) for user in users_data]

auth_service = AuthService()
