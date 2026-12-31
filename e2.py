import os
import re
import time
import base64
import argparse
from pathlib import Path

import pandas as pd
import requests

PASTA_BASE = Path(__file__).resolve().parent

# Configuração opcional: defina GITHUB_TOKEN no ambiente para aumentar o limite da API (de 60 para 5000 req/hora)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
HEADERS = {"Accept": "application/vnd.github.v3+json"}
if GITHUB_TOKEN:
    HEADERS["Authorization"] = f"token {GITHUB_TOKEN}"

# Padrões de arquivos do critério E2
DOCKER_FILES = [
    r"(^|/)Dockerfile(\..+)?$",
    r"(^|/)docker-compose(\..+)?\.ya?ml$",
    r"(^|/)\.devcontainer/devcontainer\.json$",
]

LOCKFILES = [
    r"(^|/)package-lock\.json$",
    r"(^|/)yarn\.lock$",
    r"(^|/)pnpm-lock\.yaml$",
    r"(^|/)poetry\.lock$",
    r"(^|/)Pipfile\.lock$",
    r"(^|/)requirements\.txt$",
    r"(^|/)uv\.lock$",
    r"(^|/)Cargo\.lock$",
    r"(^|/)go\.sum$",
    r"(^|/)Gemfile\.lock$",
    r"(^|/)composer\.lock$",
    r"(^|/)packages\.lock\.json$",
]

TOOLCHAIN_FILES = [
    r"(^|/)\.python-version$",
    r"(^|/)\.nvmrc$",
    r"(^|/)\.node-version$",
    r"(^|/)rust-toolchain(\.toml)?$",
    r"(^|/)\.java-version$",
    r"(^|/)\.sdkmanrc$",
    r"(^|/)\.tool-versions$",
    r"(^|/)global\.json$",
    r"(^|/)go\.mod$",
]

# Padrões de risco dentro de Dockerfiles / Compose
GPU_PATTERN = re.compile(r"(nvidia|cuda|--gpus|runtime:\s*nvidia)", re.IGNORECASE)
CREDENTIAL_PATTERN = re.compile(
    r"(API_KEY|SECRET_KEY|ACCESS_TOKEN|PASSWORD|AWS_SECRET|PRIVATE_KEY)", re.IGNORECASE
)
EXTERNAL_SERVICE_PATTERN = re.compile(
    r"(postgres|mysql|mongodb|redis|rabbitmq|kafka|elasticsearch)", re.IGNORECASE
)


def parse_repo_url(repo_input: str) -> tuple[str, str]:
    """Extrai (owner, repo) de uma URL do GitHub ou string 'owner/repo'."""
    clean = str(repo_input).strip().rstrip("/").replace(".git", "")
    parts = clean.split("/")
    if len(parts) < 2:
        raise ValueError(f"Formato de repositório inválido: '{repo_input}'")
    return parts[-2], parts[-1]


def detectar_coluna_repositorio(df: pd.DataFrame) -> str:
    """Identifica qual coluna do CSV contém o identificador ou URL do repositório."""
    candidatas = [
        "html_url",
        "url",
        "repo_url",
        "repository",
        "full_name",
        "repo_name",
        "name_with_owner",
        "repositorio",
    ]
    mapa_lower = {col.lower(): col for col in df.columns}
    for cand in candidatas:
        if cand in mapa_lower:
            return mapa_lower[cand]

    raise ValueError(
        f"Nenhuma coluna de URL ou 'owner/repo' encontrada. Colunas disponíveis: {list(df.columns)}"
    )


def get_repo_tree(owner: str, repo: str) -> list[str]:
    """Obtém a árvore completa de arquivos do branch padrão."""
    repo_url = f"https://api.github.com/repos/{owner}/{repo}"
    r = requests.get(repo_url, headers=HEADERS, timeout=15)
    r.raise_for_status()
    default_branch = r.json()["default_branch"]

    tree_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{default_branch}?recursive=1"
    r_tree = requests.get(tree_url, headers=HEADERS, timeout=15)
    r_tree.raise_for_status()
    return [item["path"] for item in r_tree.json().get("tree", []) if item["type"] == "blob"]


def get_file_content(owner: str, repo: str, path: str) -> str:
    """Baixa e decodifica o conteúdo de um arquivo específico."""
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"
    r = requests.get(url, headers=HEADERS, timeout=15)
    if r.status_code != 200:
        return ""
    data = r.json()
    if data.get("encoding") == "base64":
        return base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
    return ""


def match_patterns(files: list[str], patterns: list[str]) -> list[str]:
    return [f for f in files if any(re.search(p, f) for p in patterns)]


def evaluate_e2(repo_input: str) -> dict:
    owner, repo = parse_repo_url(repo_input)
    files = get_repo_tree(owner, repo)

    docker_matches = match_patterns(files, DOCKER_FILES)
    lockfile_matches = match_patterns(files, LOCKFILES)
    toolchain_matches = match_patterns(files, TOOLCHAIN_FILES)

    has_gpu_req = False
    has_cred_req = False
    external_services = set()

    for d_file in docker_matches[:5]:
        content = get_file_content(owner, repo, d_file)
        if GPU_PATTERN.search(content):
            has_gpu_req = True
        if CREDENTIAL_PATTERN.search(content):
            has_cred_req = True
        for svc in EXTERNAL_SERVICE_PATTERN.findall(content):
            external_services.add(svc.lower())

    has_docker = len(docker_matches) > 0
    has_lockfile = len(lockfile_matches) > 0
    has_toolchain = len(toolchain_matches) > 0 or has_docker

    aprovado_e2 = (
        has_docker
        and has_lockfile
        and has_toolchain
        and not has_gpu_req
        and not has_cred_req
    )

    return {
        "repositorio": f"{owner}/{repo}",
        "aprovado_E2": aprovado_e2,
        "erro": "",
        "1_docker_encontrado": has_docker,
        "arquivos_docker": "; ".join(docker_matches),
        "2_lockfile_encontrado": has_lockfile,
        "arquivos_lockfile": "; ".join(lockfile_matches[:5]),
        "3_toolchain_definida": has_toolchain,
        "arquivos_toolchain": "; ".join(toolchain_matches),
        "4_sem_gpu": not has_gpu_req,
        "5_sem_credenciais_explicitas": not has_cred_req,
        "alerta_servicos_compose": "; ".join(sorted(external_services)),
    }


def processar_csv_linguagem(
    linguagem: str, pasta_entrada: Path, pasta_saida: Path, limite: int, pausa: float
) -> None:
    """Lê repositorios_<linguagem>.csv, avalia cada repositório e salva o resultado em CSV."""
    slug = linguagem.strip().lower()
    arquivo_entrada = pasta_entrada / f"repositorios_{slug}.csv"

    if not arquivo_entrada.exists():
        print(f"⚠️  Arquivo não encontrado: {arquivo_entrada}. Pulando '{linguagem}'.")
        return

    df = pd.read_csv(arquivo_entrada)
    coluna_repo = detectar_coluna_repositorio(df)
    repos = df[coluna_repo].dropna().tolist()

    if limite > 0:
        repos = repos[:limite]

    print(f"\n📂 Processando {arquivo_entrada.name} ({len(repos)} repositórios usando coluna '{coluna_repo}')...")

    resultados = []
    for idx, repo_val in enumerate(repos, start=1):
        try:
            res = evaluate_e2(repo_val)
            status = "APROVADO" if res["aprovado_E2"] else "REPROVADO"
            print(f"  [{idx}/{len(repos)}] [{status}] {res['repositorio']}")
        except Exception as e:
            res = {
                "repositorio": str(repo_val),
                "aprovado_E2": False,
                "erro": str(e),
                "1_docker_encontrado": False,
                "arquivos_docker": "",
                "2_lockfile_encontrado": False,
                "arquivos_lockfile": "",
                "3_toolchain_definida": False,
                "arquivos_toolchain": "",
                "4_sem_gpu": False,
                "5_sem_credenciais_explicitas": False,
                "alerta_servicos_compose": "",
            }
            print(f"  [{idx}/{len(repos)}] [ERRO] {repo_val}: {e}")

        resultados.append(res)
        if pausa > 0:
            time.sleep(pausa)

    pasta_saida.mkdir(parents=True, exist_ok=True)
    arquivo_saida = pasta_saida / f"avaliacao_e2_{slug}.csv"
    pd.DataFrame(resultados).to_csv(arquivo_saida, index=False, encoding="utf-8")
    print(f"💾 Resultados de {linguagem.upper()} salvos em: {arquivo_saida}")


def main():
    parser = argparse.ArgumentParser(
        description="Avalia repositórios pelo critério E2 a partir dos CSVs por linguagem."
    )
    parser.add_argument(
        "--linguagens",
        nargs="+",
        default=["go", "java", "python"],
        help="Linguagens a processar (padrão: go java python)",
    )
    parser.add_argument(
        "--pasta-entrada",
        type=Path,
        default=PASTA_BASE,
        help=f"Pasta onde estão os arquivos repositorios_<linguagem>.csv (padrão: {PASTA_BASE})",
    )
    parser.add_argument(
        "--pasta-saida",
        type=Path,
        default=PASTA_BASE,
        help=f"Pasta onde serão salvos os CSVs de avaliação (padrão: {PASTA_BASE})",
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=0,
        help="Número máximo de repositórios a avaliar por linguagem (padrão: 0 = todos)",
    )
    parser.add_argument(
        "--pausa",
        type=float,
        default=0.2,
        help="Pausa em segundos entre requisições para evitar rate limit (padrão: 0.2)",
    )
    args = parser.parse_args()

    if not GITHUB_TOKEN:
        print("⚠️  Aviso: GITHUB_TOKEN não definido. A API do GitHub limita a 60 requisições/hora.\n")

    for lang in args.linguagens:
        processar_csv_linguagem(
            linguagem=lang,
            pasta_entrada=args.pasta_entrada,
            pasta_saida=args.pasta_saida,
            limite=args.limite,
            pausa=args.pausa,
        )


if __name__ == "__main__":
    main()