"""Conta todos os repositórios agrupados por linguagem.

Lê o arquivo all_repository.parquet (fallback: all_repository.csv),
agrupa pela coluna `language` e gera:
  - um resumo no terminal (contagem + percentual, ordenado do maior para o menor);
  - um CSV com o resultado.

Uso:
    python contar_repos_por_linguagem.py
    python contar_repos_por_linguagem.py --saida contagem_linguagens.csv
"""

import argparse
from pathlib import Path

import pandas as pd

PASTA_BASE = Path(__file__).resolve().parent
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


def contar_por_linguagem(df: pd.DataFrame) -> pd.DataFrame:
    """Retorna um DataFrame com a contagem de repositórios por linguagem."""
    # Normaliza: nulos e vazios viram "Sem linguagem"
    linguagens = df["language"].fillna("").astype(str).str.strip()
    linguagens = linguagens.replace("", ROTULO_SEM_LINGUAGEM)

    contagem = linguagens.value_counts().rename_axis("linguagem").reset_index(name="total_repositorios")
    total = int(contagem["total_repositorios"].sum())
    contagem["percentual"] = (contagem["total_repositorios"] / total * 100).round(2)

    return contagem, total


def main():
    parser = argparse.ArgumentParser(
        description="Conta os repositórios do all_repository por linguagem."
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=ARQUIVO_SAIDA_PADRAO,
        help=f"Caminho do CSV de saída (padrão: {ARQUIVO_SAIDA_PADRAO.name})",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=20,
        help="Quantas linguagens exibir no terminal (padrão: 20; use 0 para todas)",
    )
    args = parser.parse_args()

    df = carregar_repositorios()
    contagem, total = contar_por_linguagem(df)

    # Salva o resultado completo em CSV
    contagem.to_csv(args.saida, index=False, encoding="utf-8")
    print(f"\n💾 Resultado completo salvo em: {args.saida} ({len(contagem)} linguagens)")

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


if __name__ == "__main__":
    main()
