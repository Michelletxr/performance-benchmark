"""Conta todos os repositórios agrupados por linguagem e exporta repositórios de linguagens específicas.

Lê o arquivo all_repository.parquet (fallback: all_repository.csv),
agrupa pela coluna `language` e gera:
- um resumo no terminal (contagem + percentual, ordenado do maior para o menor);
- um CSV com o resumo da contagem;
- um CSV individual com todos os repositórios para cada linguagem solicitada em --linguagens.

Uso:
    python contar_repos_por_linguagem.py
    python contar_repos_por_linguagem.py --linguagens java go
    python contar_repos_por_linguagem.py --linguagens python "c++" --pasta-saida ./filtrados
"""

import argparse
import re
from pathlib import Path

import pandas as pd

PASTA_BASE = Path("C:\\Users\\miche\\OneDrive\\Documentos\\performance-benchmark\\dataset")
print(f"📂 Pasta base para arquivos: {PASTA_BASE.resolve()}")
ARQUIVO_PARQUET = PASTA_BASE / "all_repository.parquet"
ARQUIVO_CSV = PASTA_BASE / "all_repository.csv"
ARQUIVO_SAIDA_PADRAO = PASTA_BASE / "contagem_repos_por_linguagem.csv"

ROTULO_SEM_LINGUAGEM = "Sem linguagem"


def carregar_repositorios() -> pd.DataFrame:
    """Carrega os dados de repositórios (parquet, com fallback para CSV)."""
    if ARQUIVO_PARQUET.exists():
        print(f"📂 Lendo {ARQUIVO_PARQUET.name} ...")
        return pd.read_parquet(ARQUIVO_PARQUET)

    if ARQUIVO_CSV.exists():
        print(f"📂 Lendo {ARQUIVO_CSV.name} ...")
        return pd.read_csv(ARQUIVO_CSV)

    raise FileNotFoundError(
        f"Nenhum arquivo de dados encontrado em {PASTA_BASE}. "
        f"Procurei por {ARQUIVO_PARQUET.name} e {ARQUIVO_CSV.name}."
    )


def contar_por_linguagem(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Retorna um DataFrame com a contagem de repositórios por linguagem e o total."""
    linguagens = df["language"].fillna("").astype(str).str.strip()
    linguagens = linguagens.replace("", ROTULO_SEM_LINGUAGEM)

    contagem = (
        linguagens.value_counts()
        .rename_axis("linguagem")
        .reset_index(name="total_repositorios")
    )
    total = int(contagem["total_repositorios"].sum())
    contagem["percentual"] = (contagem["total_repositorios"] / total * 100).round(2)

    return contagem, total


def sanitizar_nome_arquivo(nome: str) -> str:
    """Converte nomes de linguagens em slugs seguros para nomes de arquivo (ex: 'C++' -> 'cpp')."""
    nome_limpo = nome.strip().lower()
    nome_limpo = nome_limpo.replace("++", "pp").replace("#", "sharp")
    nome_limpo = re.sub(r"[^a-z0-9_-]+", "_", nome_limpo)
    return nome_limpo.strip("_") or "desconhecida"


def exportar_repos_por_linguagem(
    df: pd.DataFrame, linguagens_alvo: list[str], pasta_destino: Path
) -> None:
    """Filtra o DataFrame para cada linguagem solicitada e salva um CSV individual."""
    pasta_destino.mkdir(parents=True, exist_ok=True)
    coluna_normalizada = df["language"].fillna("").astype(str).str.strip().str.lower()

    print("\n📦 Exportando repositórios filtrados:")
    for lang in linguagens_alvo:
        alvo_norm = lang.strip().lower()
        df_filtrado = df[coluna_normalizada == alvo_norm]

        if df_filtrado.empty:
            print(f"   ⚠️  Nenhum repositório encontrado para '{lang}'. Arquivo não gerado.")
            continue

        slug = sanitizar_nome_arquivo(lang)
        caminho_arquivo = pasta_destino / f"repositorios_{slug}.csv"
        df_filtrado.to_csv(caminho_arquivo, index=False, encoding="utf-8")
        print(f"   ✅ {lang}: {len(df_filtrado):,} repositórios -> {caminho_arquivo}")


def main():
    parser = argparse.ArgumentParser(
        description="Conta os repositórios por linguagem e exporta CSVs individuais por linguagem."
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=ARQUIVO_SAIDA_PADRAO,
        help=f"Caminho do CSV de resumo da contagem (padrão: {ARQUIVO_SAIDA_PADRAO.name})",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=20,
        help="Quantas linguagens exibir no terminal (padrão: 20; use 0 para todas)",
    )
    parser.add_argument(
        "--linguagens",
        nargs="+",
        default=[],
        help="Lista de linguagens para exportar os repositórios em CSVs separados (ex: --linguagens java go)",
    )
    parser.add_argument(
        "--pasta-saida",
        type=Path,
        default=PASTA_BASE,
        help=f"Pasta onde os CSVs das linguagens serão salvos (padrão: {PASTA_BASE})",
    )
    args = parser.parse_args()

    df = carregar_repositorios()
    contagem, total = contar_por_linguagem(df)

    # Salva o resultado completo da contagem em CSV
    contagem.to_csv(args.saida, index=False, encoding="utf-8")
    print(f"\n💾 Resumo da contagem salvo em: {args.saida} ({len(contagem)} linguagens)")

    # Resumo no terminal
    print(f"\n🧮 Total de repositórios: {total:,}\n")
    print(f"{'Linguagem':<30} {'Repositórios':>15} {'Percentual':>11}")
    print("-" * 58)

    exibicao = contagem if args.top == 0 else contagem.head(args.top)
    for _, linha in exibicao.iterrows():
        print(
            f"{linha['linguagem']:<30} "
            f"{linha['total_repositorios']:>15,} "
            f"{linha['percentual']:>10.2f}%"
        )

    outras = len(contagem) - len(exibicao)
    if outras > 0:
        soma_restante = contagem["total_repositorios"].sum() - exibicao["total_repositorios"].sum()
        print("-" * 58)
        print(f"{f'... outras {outras} linguagens':<30} {soma_restante:>15,}")

    # Exporta os CSVs individuais caso --linguagens tenha sido informado
    if args.linguagens:
        exportar_repos_por_linguagem(df, args.linguagens, args.pasta_saida)


if __name__ == "__main__":
    main()