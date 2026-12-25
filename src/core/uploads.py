import re

from fastapi import HTTPException, UploadFile

TIPOS_IMAGEM = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}
TAMANHO_MAXIMO = 10 * 1024 * 1024  # 10 MB, o limite informado na tela


async def ler_imagem(arquivo: UploadFile) -> bytes:
    """Lê o arquivo enviado, aceitando apenas imagens de até 10 MB."""
    if arquivo.content_type not in TIPOS_IMAGEM:
        raise HTTPException(status_code=400, detail="Envie uma imagem PNG, JPG, WEBP ou GIF.")
    conteudo = await arquivo.read(TAMANHO_MAXIMO + 1)
    if len(conteudo) > TAMANHO_MAXIMO:
        raise HTTPException(status_code=400, detail="A imagem deve ter no máximo 10 MB.")
    return conteudo


def nome_seguro(nome: str | None) -> str:
    """Remove caminhos e caracteres que alterariam o destino no Storage."""
    base = re.split(r"[\\/]", nome or "")[-1]
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base).lstrip(".")
    return base[-100:] or "arquivo"
