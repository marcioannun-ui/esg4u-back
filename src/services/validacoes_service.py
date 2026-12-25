import asyncio
import csv
import html
import io

from src.repository.validacoes_repository import validacoes_repository
from src.repository.pergunta_repository import pergunta_repository
from src.repository.respostas_repository import resposta_repository
from src.repository.evidencias_repository import evidencias_repository
from src.repository.user_repository import user_repository
from src.services.email_service import email_service
from src.services.score_service import recalcular_score


class ValidacoesService:

    async def pedir_validacao(self, payload: dict, usuario_email: str):
        """
        POST /validacoes/pedir_validacao
        payload: { id_resposta, pedido_por (email), avaliador_email (email), avaliador_nome (opcional, só para e-mail) }
        """
        id_resposta = payload.get("id_resposta")
        pedido_por = payload.get("pedido_por")     # email
        avaliador = payload.get("avaliador_email") # email

        if not id_resposta or not pedido_por or not avaliador:
            return {"status": 400, "erro": "Campos obrigatórios não preenchidos"}

        # Garante que o usuário autenticado é o mesmo do pedido_por
        if str(usuario_email) != str(pedido_por):
            return {"status": 403, "erro": "Você só pode pedir validação para suas próprias respostas"}

        # RN: avaliador != pedido_por
        if str(pedido_por).lower() == str(avaliador).lower():
            return {"status": 403, "erro": "O avaliador não pode ser a mesma pessoa que pediu a validação"}

        # Verificar se já existe validação para esta resposta
        res_existente = await validacoes_repository.listar_validacoes_por_email_e_resposta(pedido_por, id_resposta)
        if res_existente.status_code == 200 and res_existente.json():
            return {"status": 409, "erro": "Já existe uma solicitação de validação para esta resposta."}

        # Buscar pontuação base da resposta
        res_resposta = await resposta_repository.buscar_por_id(id_resposta)
        if res_resposta.status_code != 200 or not res_resposta.json():
            return {"status": 400, "erro": "Resposta não encontrada"}

        resposta = res_resposta.json()[0]
        solicitante = await user_repository.find_by_email(pedido_por)
        if (
            solicitante.status_code != 200
            or not solicitante.json()
            or str(solicitante.json()[0]["id"]) != str(resposta["respondido_por"])
        ):
            return {"status": 403, "erro": "Você só pode pedir validação para suas próprias respostas"}

        pontuacao_base = resposta["pontuacao"]

        # Montar payload final — validado sempre "pendente" na criação
        validacao_payload = {
            "id_resposta": id_resposta,
            "pedido_por": pedido_por,
            "avaliador": avaliador,
            "validado": "pendente",
            "pontuacao": pontuacao_base,
        }

        resp_criar = await validacoes_repository.criar_validacao(validacao_payload)
        if resp_criar.status_code not in (200, 201):
            return {"status": resp_criar.status_code, "erro": resp_criar.text}

        # Enviar e-mail de notificação ao avaliador (RN1)
        pedido_por_res = await user_repository.find_by_email(pedido_por)
        avaliador_res = await user_repository.find_by_email(avaliador)

        pedido_por_user = pedido_por_res.json()[0] if (pedido_por_res.status_code == 200 and pedido_por_res.json()) else None
        avaliador_user = avaliador_res.json()[0] if (avaliador_res.status_code == 200 and avaliador_res.json()) else None

        if pedido_por_user:
            # Nome do avaliador: usa o cadastrado ou o nome enviado no payload
            nome_avaliador = (
                avaliador_user["nome"] if avaliador_user 
                else payload.get("avaliador_nome", avaliador)  # fallback para o email
            )
            # Email do avaliador: usa o cadastrado ou o email enviado diretamente
            email_avaliador = avaliador_user["email"] if avaliador_user else avaliador

            template_data = await user_repository.get_template_by_name("template_email_solicitacao_validacao")
            if template_data and len(template_data) > 0:
                template = template_data[0].get("conteudo", "")
                corpo = (
                    template
                    .replace("{{NOME_AVALIADOR}}", html.escape(str(nome_avaliador)))
                    .replace("{{NOME_SOLICITANTE}}", html.escape(pedido_por_user["nome"]))
                )
                asyncio.create_task(
                    asyncio.to_thread(
                        email_service.send_email,
                        email_avaliador,
                        "Solicitação de validação ESG4U",
                        corpo,
                    )
                )
            else:
                print("Aviso: Template 'template_email_solicitacao_validacao' não encontrado.")
        else:
            print("Aviso: Usuário solicitante não encontrado para enviar e-mail.")

        return {"status": 201, "sucesso": "Validação solicitada"}

    async def validar(self, validacao_id: int, payload: dict, usuario_email: str):
        """
        PUT /validacoes/validar/{validacao_id}
        payload: { validado: "validado" | "rejeitado" }
        """
        # Buscar validação
        res_val = await validacoes_repository.buscar_por_id(validacao_id)
        if res_val.status_code != 200 or not res_val.json():
            return {"status": 400, "erro": "Validação não encontrada"}

        validacao = res_val.json()[0]
        if str(validacao["avaliador"]).lower() != str(usuario_email).lower():
            return {"status": 403, "erro": "Apenas o avaliador indicado pode responder a esta validação"}
        if validacao["validado"] != "pendente":
            return {"status": 409, "erro": "Esta validação já foi respondida"}
        if payload.get("validado") not in ("validado", "rejeitado"):
            return {"status": 400, "erro": "Decisão inválida"}
        id_resposta = validacao["id_resposta"]
        pedido_por_email = validacao["pedido_por"]   # email
        avaliador_email = validacao["avaliador"]     # email
        decisao = payload.get("validado")
        pontuacao_base = validacao["pontuacao"]

        # RN1: calcular pontuação com multiplicador
        res_evid = await evidencias_repository.buscar_por_resposta(id_resposta)
        has_evidencia = res_evid and res_evid.status_code == 200 and res_evid.json()

        if decisao == "validado":
            fator = 1.7 if has_evidencia else 1.2
            pontuacao_final = round(pontuacao_base * fator, 2)
        else:
            # Rejeitado: mantém pontuação base
            pontuacao_final = pontuacao_base

        # Atualizar validação
        resp_update = await validacoes_repository.atualizar_validacao(
            validacao_id,
            {"validado": decisao, "pontuacao": pontuacao_final},
        )
        if resp_update.status_code not in (200, 204):
            return {"status": resp_update.status_code, "erro": resp_update.text}

        # Buscar usuários pelo email para obter o ID (necessário para atualizar score/reputação)
        res_pedido_por = await user_repository.find_by_email(pedido_por_email)
        res_avaliador = await user_repository.find_by_email(avaliador_email)

        if not (res_pedido_por.status_code == 200 and res_pedido_por.json()):
            return {"status": 400, "erro": "Usuário solicitante não encontrado"}
        if not (res_avaliador.status_code == 200 and res_avaliador.json()):
            return {"status": 400, "erro": "Usuário avaliador não encontrado"}

        pedido_por_user = res_pedido_por.json()[0]
        avaliador_user = res_avaliador.json()[0]

        # RN1: Recalcular score_esg do solicitante (usando email como chave nas validações)
        await recalcular_score(str(pedido_por_user["id"]), pedido_por_email)

        # RN2: Reputação do avaliador: sempre +10
        await self._atualizar_reputacao(str(avaliador_user["id"]), delta=10)

        # RN2: Reputação do solicitante: +10 se validado, -10 se rejeitado
        delta_solicitante = 10 if decisao == "validado" else -10
        await self._atualizar_reputacao(str(pedido_por_user["id"]), delta=delta_solicitante)

        return {"status": 200, "sucesso": "Resposta avaliada"}

    async def _atualizar_reputacao(self, usuario_id: str, delta: int):
        """Incrementa ou decrementa a reputação de um usuário."""
        res_user = await user_repository.find_by_id(usuario_id)
        if res_user.status_code != 200 or not res_user.json():
            print(f"Aviso: Usuário {usuario_id} não encontrado para atualizar reputação.")
            return

        reputacao_atual = res_user.json()[0].get("reputacao") or 0
        resp_update = await user_repository.update_user(
            usuario_id,
            {"reputacao": reputacao_atual + delta},
        )
        if resp_update.status_code not in (200, 204):
            print(f"Erro ao atualizar reputação do usuário {usuario_id}: {resp_update.text}")

    async def listar_por_avaliador(self, avaliador_email: str):
        """
        GET /validacoes/{avaliador_email}
        Busca validações atribuídas ao avaliador e enriquece com
        dados da resposta, pergunta e evidência do solicitante.
        """
        # RN6: Buscar validações onde este e-mail é o avaliador
        res_vals = await validacoes_repository.listar_por_avaliador_email(avaliador_email)
        if res_vals.status_code != 200 or not res_vals.json():
            return {"status": 204, "sucesso": "Nenhum registro encontrado"}

        validacoes = res_vals.json()
        resultado = []

        for v in validacoes:
            id_resposta = v["id_resposta"]

            # Buscar resposta (pertence ao solicitante)
            res_resposta = await resposta_repository.buscar_por_id(id_resposta)
            if res_resposta.status_code != 200 or not res_resposta.json():
                continue
            resposta = res_resposta.json()[0]

            # Buscar pergunta a partir do id_pergunta da resposta
            res_pergunta = await pergunta_repository.buscar_por_id(resposta["id_pergunta"])
            if res_pergunta.status_code != 200 or not res_pergunta.json():
                continue
            pergunta = res_pergunta.json()[0]

            # RN5: Buscar evidência atrelada à resposta
            evid = None
            res_evid = await evidencias_repository.buscar_por_resposta(id_resposta)
            if res_evid and res_evid.status_code == 200 and res_evid.json():
                e = res_evid.json()[0]
                evid = {
                    "id_evidencia": e["id"],
                    "evidencia": e["evidencia"],
                    "pontuacao": e["pontuacao"],
                    "dt_postagem": e["created_at"],
                }

            resultado.append({
                "id_pergunta": pergunta["id"],
                "pergunta": pergunta["pergunta"],
                "eixo_esg": pergunta["eixo_esg"],
                "resposta": {
                    "id_resposta": id_resposta,
                    "pontuacao": resposta["pontuacao"],
                },
                "evidencia": evid,
                "validacao": {
                    "id_validacao": v["id"],
                    "validado": v["validado"],
                    "pedido_por": v["pedido_por"],
                    "pontuacao": v["pontuacao"],
                },
            })

        if not resultado:
            return {"status": 204, "sucesso": "Nenhum registro encontrado"}

        return {"status": 200, "data": resultado}

    async def listar_minhas_validacoes(self, pedido_por_email: str):
        """
        GET /validacoes/minhas_validacoes/{pedido_por_email}
        Retorna todas as perguntas respondidas pelo usuário,
        com evidência e validação (null se não houver).
        """
        # RN2: Buscar usuário pelo email
        res_user = await user_repository.find_by_email(pedido_por_email)
        if res_user.status_code != 200 or not res_user.json():
            return {"status": 400, "erro": "Usuário não encontrado"}
        usuario = res_user.json()[0]
        usuario_id = str(usuario["id"])

        # RN3: Listar perguntas ativas
        res_perguntas = await pergunta_repository.listar_ativas()
        if res_perguntas.status_code != 200:
            return {"status": res_perguntas.status_code, "erro": res_perguntas.text}
        perguntas = res_perguntas.json() or []

        # RN4: Listar respostas do usuário
        res_respostas = await resposta_repository.listar_por_usuario(usuario_id)
        if res_respostas.status_code != 200:
            return {"status": res_respostas.status_code, "erro": res_respostas.text}
        respostas = res_respostas.json() or []

        mapa_respostas = {r["id_pergunta"]: r for r in respostas}
        ids_respostas = [r["id"] for r in respostas]

        # RN5: Buscar evidências
        mapa_evidencias = {}
        if ids_respostas:
            res_evids = await evidencias_repository.listar_por_respostas(ids_respostas)
            if res_evids and res_evids.status_code == 200:
                for e in res_evids.json():
                    mapa_evidencias[e["id_resposta"]] = e

        # RN6: Buscar validações onde este usuário é o solicitante
        res_vals = await validacoes_repository.listar_por_pedido_por_email(pedido_por_email)
        mapa_validacoes = {}
        if res_vals.status_code == 200 and res_vals.json():
            for v in res_vals.json():
                mapa_validacoes[v["id_resposta"]] = v

        resultado = []
        for perg in perguntas:
            resposta = mapa_respostas.get(perg["id"])
            if not resposta:
                continue  # pergunta sem resposta do usuário — ignorar

            id_resp = resposta["id"]
            evid_raw = mapa_evidencias.get(id_resp)
            val_raw = mapa_validacoes.get(id_resp)

            evid = None
            if evid_raw:
                evid = {
                    "id_evidencia": evid_raw["id"],
                    "evidencia": evid_raw["evidencia"],
                    "pontuacao": evid_raw["pontuacao"],
                    "dt_postagem": evid_raw["created_at"],
                }

            # validacao é null se não houver solicitação ainda
            validacao = None
            if val_raw:
                validacao = {
                    "id_validacao": val_raw["id"],
                    "validado": val_raw["validado"],
                    "avaliador": val_raw["avaliador"],
                    "pontuacao": val_raw["pontuacao"],
                }

            resultado.append({
                "id_pergunta": perg["id"],
                "pergunta": perg["pergunta"],
                "eixo_esg": perg["eixo_esg"],
                "resposta": {
                    "id_resposta": id_resp,
                    "pontuacao": resposta["pontuacao"],
                },
                "evidencia": evid,
                "validacao": validacao,  # None se não houver validação
            })

        if not resultado:
            return {"status": 204, "sucesso": "Nenhum registro encontrado"}

        return {"status": 200, "data": resultado}

    async def listar_todas_admin(
        self,
        page: int,
        per_page: int,
        filtro_pedido_por: str | None = None,
        filtro_avaliador: str | None = None,
    ):
        """
        GET /validacoes/
        Lista paginada de todas as validações para o admin.
        Enriquece cada validação com dados da pergunta.
        RN4: filtro pedido_por filtra por nome, avaliador filtra por email.
        RN6: pedido_por retorna o nome do usuário.
        """
        resp = await validacoes_repository.listar_todas_paginado(
            page=page,
            per_page=per_page,
            filtro_pedido_por=filtro_pedido_por,
            filtro_avaliador=filtro_avaliador,
        )

        if resp.status_code not in (200, 206):
            return {"status": resp.status_code, "erro": resp.text}

        validacoes_raw = resp.json() or []

        # Extrai total de registros do header Content-Range (ex: "0-9/42")
        content_range = resp.headers.get("content-range", "")
        try:
            total = int(content_range.split("/")[1])
        except (IndexError, ValueError):
            total = len(validacoes_raw)

        # Filtro por nome do pedido_por (feito em memória pois a coluna guarda email)
        # Busca o nome de cada solicitante único e filtra
        if filtro_pedido_por:
            emails_unicos = list({v["pedido_por"] for v in validacoes_raw})
            mapa_nomes: dict[str, str] = {}
            for email in emails_unicos:
                res_u = await user_repository.find_by_email(email)
                if res_u.status_code == 200 and res_u.json():
                    mapa_nomes[email] = res_u.json()[0].get("nome", email)
                else:
                    mapa_nomes[email] = email

            validacoes_raw = [
                v for v in validacoes_raw
                if filtro_pedido_por.lower() in mapa_nomes.get(v["pedido_por"], "").lower()
            ]
            total = len(validacoes_raw)  # recalcula após filtro em memória
        else:
            # Monta mapa de nomes para todos sem filtro
            emails_unicos = list({v["pedido_por"] for v in validacoes_raw})
            mapa_nomes = {}
            for email in emails_unicos:
                res_u = await user_repository.find_by_email(email)
                if res_u.status_code == 200 and res_u.json():
                    mapa_nomes[email] = res_u.json()[0].get("nome", email)
                else:
                    mapa_nomes[email] = email

        if not validacoes_raw:
            return {"status": 204, "sucesso": "Nenhuma validação encontrada"}

        # Enriquece com dados da pergunta via resposta
        resultado = []
        for v in validacoes_raw:
            res_resposta = await resposta_repository.buscar_por_id(v["id_resposta"])
            if res_resposta.status_code != 200 or not res_resposta.json():
                continue
            resposta = res_resposta.json()[0]

            res_pergunta = await pergunta_repository.buscar_por_id(resposta["id_pergunta"])
            if res_pergunta.status_code != 200 or not res_pergunta.json():
                continue
            pergunta = res_pergunta.json()[0]

            resultado.append({
                "id_pergunta": pergunta["id"],
                "pergunta": pergunta["pergunta"],
                "eixo_esg": pergunta["eixo_esg"],
                "resposta": {
                    "id_resposta": v["id_resposta"],
                    "pontuacao": resposta["pontuacao"],
                },
                "validacao": {
                    "id_validacao": v["id"],
                    "validado": v["validado"],
                    "pedido_por": mapa_nomes.get(v["pedido_por"], v["pedido_por"]),  # RN6: nome
                    "avaliador": v["avaliador"],
                    "pontuacao": v["pontuacao"],
                },
            })

        pages = max(1, -(-total // per_page))  # ceil division

        return {
            "status": 200,
            "data": {
                "validacoes": resultado,
                "registros": total,
                "pages": pages,
                "page": page,
                "per_page": per_page,
                "prox_page": page < pages,
                "prev_page": page > 1,
            },
        }

    async def exportar_validacoes_csv(self):
        """
        GET /validacoes/exportar_csv
        Exporta todos os registros de validação como CSV.
        """

        resp = await validacoes_repository.listar_todas_para_exportacao()
        if resp.status_code not in (200, 206):
            return None

        validacoes = resp.json() or []
        if not validacoes:
            return None

        # Enriquece pedido_por com nome do usuário
        emails_unicos = list({v["pedido_por"] for v in validacoes})
        mapa_nomes: dict[str, str] = {}
        for email in emails_unicos:
            res_u = await user_repository.find_by_email(email)
            if res_u.status_code == 200 and res_u.json():
                mapa_nomes[email] = res_u.json()[0].get("nome", email)
            else:
                mapa_nomes[email] = email

        output = io.StringIO()
        fieldnames = ["id", "pedido_por", "avaliador", "validado", "pontuacao", "id_resposta", "created_at"]
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()

        for v in validacoes:
            writer.writerow({
                **v,
                "pedido_por": mapa_nomes.get(v["pedido_por"], v["pedido_por"]),  # nome em vez de email
            })

        output.seek(0)
        return output.getvalue()

validacoes_service = ValidacoesService()