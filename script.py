from pathlib import Path

import pandas as pd


ARQUIVO_DADOS = Path(__file__).resolve().parent / "all_repository.parquet"
ARQUIVO_CSV = Path(__file__).resolve().parent / "all_repository.csv"

all_repository = pd.read_parquet(ARQUIVO_DADOS)


def salvar_csv(dataframe, caminho=ARQUIVO_CSV):
    dataframe.to_csv(caminho, index=False, encoding="utf-8")
    return caminho


if __name__ == "__main__":
    print(f"Dados carregados: {len(all_repository)} linhas e {len(all_repository.columns)} colunas.")

    caminho_csv = salvar_csv(all_repository)
    print(f"CSV salvo em: {caminho_csv}")
    print(all_repository.head())
