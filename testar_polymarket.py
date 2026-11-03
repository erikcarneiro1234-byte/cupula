"""Confere se a chave e a carteira da Polymarket estão certas. NÃO faz aposta nenhuma."""
from bot import clob
from py_clob_client.clob_types import AssetType, BalanceAllowanceParams

c = clob()
saldo = c.get_balance_allowance(BalanceAllowanceParams(asset_type=AssetType.COLLATERAL))
print(f"\nConectou! Saldo disponível na Polymarket: US$ {int(saldo['balance']) / 1e6:.2f}")
print("Se esse valor bate com o do site, está tudo configurado.")
