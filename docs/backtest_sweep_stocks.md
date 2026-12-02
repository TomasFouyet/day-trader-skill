# Backtest: barrido de liquidez -> MSS -> entrada limite, acciones de EE. UU.

Generado por `python3 trader-analyst/sweep_stocks.py` (solo libreria estandar, nunca coloca ordenes ni toca trader-broker). Datos hasta el cierre del 2026-12-01 (la fuente de cada seccion se indica en ella). Costos: 0.10% por lado (comision 0.05% + slippage 0.05%). Semilla de la linea base: 20261202.

Parametros (fijados antes de correr el fuera de muestra, no se ajustaron despues): swings N=5, barrido expira a 10 velas, MSS sobre el ultimo swing contrario formado tras el barrido, entrada limite en el FVG de la vela de desplazamiento o 50% del tramo, stop = extremo del barrido -/+ 0.25 ATR(14), objetivo 2R, orden expira a 10 velas, time stop al dia habil 7, un setup por simbolo a la vez.

Simbolos (40): AAPL, MSFT, NVDA, GOOGL, AMZN, META, AMD, ORCL, CRM, ADBE, INTC, NFLX, JPM, BAC, GS, V, MA, JNJ, UNH, PFE, LLY, MRK, ABBV, WMT, COST, KO, PEP, MCD, NKE, HD, DIS, TSLA, XOM, CVX, CAT, BA, LMT, UPS, VZ, NEE.

## Resumen

Largos = lo unico operable en Fintual; cortos solo en el backtest. Expectancy neta de costos. (!) = menos de 30 trades.

| Velas | Regla | Lado | Periodo | Setups | Trades | Expect. R | Azar (1er sorteo) R | Azar promedio R | Sorteos >= estrategia |
|---|---|---|---|---|---|---|---|---|---|
| diarias | literal N=5 | Largos | en muestra | 3 | 1 (!) | -0.295 | +1.290 | +0.063 | 66% |
| diarias | literal N=5 | Largos | FUERA de muestra | 2 | 2 (!) | +0.202 | -0.056 | +0.017 | 32% |
| diarias | literal N=5 | Cortos | en muestra | 5 | 3 (!) | -0.361 | -0.574 | -0.070 | 79% |
| diarias | literal N=5 | Cortos | FUERA de muestra | 3 | 3 (!) | +0.508 | -0.179 | -0.048 | 6% |
| diarias | fractal 2 | Largos | en muestra | 73 | 46 | -0.248 | -0.069 | +0.011 | 99% |
| diarias | fractal 2 | Largos | FUERA de muestra | 43 | 30 | +0.035 | -0.266 | +0.023 | 46% |
| diarias | fractal 2 | Cortos | en muestra | 53 | 39 | -0.004 | -0.091 | -0.103 | 22% |
| diarias | fractal 2 | Cortos | FUERA de muestra | 36 | 30 | -0.111 | -0.181 | -0.091 | 55% |
| 1 hora | literal N=5 | Largos | en muestra | 30 | 28 (!) | +0.461 | -0.323 | +0.008 | 6% |
| 1 hora | literal N=5 | Largos | FUERA de muestra | 43 | 33 | -0.063 | +0.256 | -0.064 | 49% |
| 1 hora | literal N=5 | Cortos | en muestra | 29 | 20 (!) | -0.238 | -0.384 | -0.197 | 54% |
| 1 hora | literal N=5 | Cortos | FUERA de muestra | 32 | 27 (!) | -0.496 | +0.111 | -0.084 | 93% |
| 1 hora | fractal 2 | Largos | en muestra | 304 | 226 | +0.003 | -0.013 | +0.020 | 56% |
| 1 hora | fractal 2 | Largos | FUERA de muestra | 224 | 165 | -0.160 | -0.055 | -0.052 | 84% |
| 1 hora | fractal 2 | Cortos | en muestra | 280 | 205 | -0.233 | -0.207 | -0.239 | 46% |
| 1 hora | fractal 2 | Cortos | FUERA de muestra | 196 | 158 | -0.125 | -0.171 | -0.141 | 42% |

### Veredicto general (largos fuera de muestra, lo operable en Fintual)

- Diario, regla literal (MSS sobre swing N=5): fuera de muestra 2 trades, expectancy +0.202 R (+-0.486), en muestra -0.295 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. Supera al azar en promedio (+0.017 R) pero 32% de los sorteos al azar lo igualan o superan: la diferencia no es estadisticamente distinguible del azar.
- Diario, variante pre-registrada (MSS sobre fractal de 2 velas): fuera de muestra 30 trades, expectancy +0.035 R (+-0.145), en muestra -0.248 R. Practicamente IGUAL a la linea base al azar (azar +0.023 R en promedio, diferencia menor a 0.02 R): ninguna ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo.
- 1 hora, regla literal (MSS sobre swing N=5): fuera de muestra 33 trades, expectancy -0.063 R (+-0.202), en muestra +0.461 R. Practicamente IGUAL a la linea base al azar (azar -0.064 R en promedio, diferencia menor a 0.02 R): ninguna ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- 1 hora, variante pre-registrada (MSS sobre fractal de 2 velas): fuera de muestra 165 trades, expectancy -0.160 R (+-0.116), en muestra +0.003 R. NO supera a la linea base al azar (azar -0.052 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.

## Velas diarias, regla literal (MSS sobre swing N=5)

En muestra: 2021-12-02 a 2024-12-01. Fuera de muestra: 2024-12-02 a 2026-12-01. Barras descartadas por datos faltantes o malos: 0.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 3 | 67% | 1 (33%) (!) | 0% | 0% | 100% | -0.295 | - | 0.00 | 0.3 | +1.290 |
| LARGOS fuera de muestra | 2 | 0% | 2 (100%) (!) | 0% | 0% | 100% | +0.202 | 0.486 | 2.42 | 0.3 | -0.056 |
| CORTOS (solo backtest) en muestra | 5 | 40% | 3 (60%) (!) | 0% | 33% | 67% | -0.361 | 0.359 | 0.12 | 1.2 | -0.574 |
| CORTOS (solo backtest) fuera de muestra | 3 | 0% | 3 (100%) (!) | 33% | 0% | 67% | +0.508 | 0.761 | 3.57 | 0.6 | -0.179 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 975 barridos -> 662 cancelados (cierre de vuelta mas alla del nivel) y 304 expirados sin MSS -> 5 MSS -> 5 setups contados. Riesgo mediano: 2.6 ATR, asi que 2R pide un movimiento de unas 5.3 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 1079 barridos -> 820 cancelados (cierre de vuelta mas alla del nivel) y 246 expirados sin MSS -> 8 MSS -> 8 setups contados. Riesgo mediano: 3.3 ATR, asi que 2R pide un movimiento de unas 6.6 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 2 | 0 | 0 |
| Largos OOS | 0 | 0 | 0 |
| Cortos IS | 1 | 0 | 1 |
| Cortos OOS | 0 | 0 | 0 |

De los invalidados por objetivo, 0 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | -0.295 | +1.290 | +0.063 | -1.061 a +1.411 | 66% |
| Largos OOS | +0.202 | -0.056 | +0.017 | -0.634 a +0.671 | 32% |
| Cortos IS | -0.361 | -0.574 | -0.070 | -0.614 a +0.598 | 79% |
| Cortos OOS | +0.508 | -0.179 | -0.048 | -0.622 a +0.546 | 6% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 0 | 0 (!) | - | - | - |
| Largos | IS | 40-60 | 2 | 1 (!) | 0% | -0.295 | 0.00 |
| Largos | IS | 60-80 | 1 | 0 (!) | - | - | - |
| Largos | IS | 80-100 | 0 | 0 (!) | - | - | - |
| Largos | OOS | 0-40 | 0 | 0 (!) | - | - | - |
| Largos | OOS | 40-60 | 1 | 1 (!) | 0% | +0.688 | inf |
| Largos | OOS | 60-80 | 1 | 1 (!) | 0% | -0.284 | 0.00 |
| Largos | OOS | 80-100 | 0 | 0 (!) | - | - | - |
| Cortos | IS | 0-40 | 1 | 0 (!) | - | - | - |
| Cortos | IS | 40-60 | 2 | 2 (!) | 0% | -0.016 | 0.82 |
| Cortos | IS | 60-80 | 1 | 1 (!) | 0% | -1.051 | 0.00 |
| Cortos | IS | 80-100 | 1 | 0 (!) | - | - | - |
| Cortos | OOS | 0-40 | 1 | 1 (!) | 0% | +0.150 | inf |
| Cortos | OOS | 40-60 | 1 | 1 (!) | 0% | -0.594 | 0.00 |
| Cortos | OOS | 60-80 | 1 | 1 (!) | 100% | +1.968 | inf |
| Cortos | OOS | 80-100 | 0 | 0 (!) | - | - | - |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 2 | 1 | -0.295 |
| Largos | IS | 50% del tramo | 1 | 0 | - |
| Largos | OOS | FVG | 2 | 2 | +0.202 |
| Largos | OOS | 50% del tramo | 0 | 0 | - |
| Cortos | IS | FVG | 4 | 3 | -0.361 |
| Cortos | IS | 50% del tramo | 1 | 0 | - |
| Cortos | OOS | FVG | 3 | 3 | +0.508 |
| Cortos | OOS | 50% del tramo | 0 | 0 | - |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | -0.261 | +0.228 |
| 0.1% | -0.295 | +0.202 |
| 0.2% | -0.328 | +0.176 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MSFT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +1.97 | 100% | 0% | 0% | inf | 0.0 |
| NVDA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| GOOGL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| AMZN | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| META | 0 / 0 / - | 1 / 1 / -0.28 | 0 / 0 / - | 0 / 0 / - | 0% | 0% | 100% | 0.00 | 0.3 |
| AMD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ORCL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CRM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +0.15 | 0% | 0% | 100% | inf | 0.0 |
| ADBE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| INTC | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NFLX | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| JPM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BAC | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| GS | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +0.15 | 0 / 0 / - | 0% | 0% | 100% | inf | 0.0 |
| V | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| JNJ | 0 / 0 / - | 0 / 0 / - | 2 / 2 / -0.62 | 0 / 0 / - | 0% | 50% | 50% | 0.00 | 1.2 |
| UNH | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| PFE | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| LLY | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MRK | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ABBV | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| WMT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| COST | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| KO | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| PEP | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MCD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NKE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| HD | 1 / 1 / -0.29 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 0% | 100% | 0.00 | 0.3 |
| DIS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| TSLA | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| XOM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -0.59 | 0% | 0% | 100% | 0.00 | 0.6 |
| CVX | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CAT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| LMT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| UPS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| VZ | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NEE | 0 / 0 / - | 1 / 1 / +0.69 | 0 / 0 / - | 0 / 0 / - | 0% | 0% | 100% | inf | 0.0 |

### Veredicto: diario, regla literal (MSS sobre swing N=5)

- Largos: fuera de muestra 2 trades, expectancy +0.202 R (+-0.486), en muestra -0.295 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. Supera al azar en promedio (+0.017 R) pero 32% de los sorteos al azar lo igualan o superan: la diferencia no es estadisticamente distinguible del azar.
- Cortos (solo backtest): fuera de muestra 3 trades, expectancy +0.508 R (+-0.761), en muestra -0.361 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. Supera al azar en promedio (-0.048 R) pero 6% de los sorteos al azar lo igualan o superan: la diferencia no es estadisticamente distinguible del azar.

## Velas diarias, variante pre-registrada (MSS sobre fractal de 2 velas)

En muestra: 2021-12-02 a 2024-12-01. Fuera de muestra: 2024-12-02 a 2026-12-01. Barras descartadas por datos faltantes o malos: 0.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 73 | 37% | 46 (63%) | 2% | 35% | 63% | -0.248 | 0.101 | 0.42 | 13.4 | -0.069 |
| LARGOS fuera de muestra | 43 | 30% | 30 (70%) | 3% | 17% | 80% | +0.035 | 0.145 | 1.12 | 2.4 | -0.266 |
| CORTOS (solo backtest) en muestra | 53 | 26% | 39 (74%) | 8% | 23% | 69% | -0.004 | 0.151 | 0.99 | 5.4 | -0.091 |
| CORTOS (solo backtest) fuera de muestra | 36 | 17% | 30 (83%) | 10% | 30% | 60% | -0.111 | 0.170 | 0.72 | 7.7 | -0.181 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 958 barridos -> 647 cancelados (cierre de vuelta mas alla del nivel) y 191 expirados sin MSS -> 116 MSS -> 116 setups contados. Riesgo mediano: 2.6 ATR, asi que 2R pide un movimiento de unas 5.3 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 1040 barridos -> 790 cancelados (cierre de vuelta mas alla del nivel) y 157 expirados sin MSS -> 89 MSS -> 89 setups contados. Riesgo mediano: 2.5 ATR, asi que 2R pide un movimiento de unas 4.9 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 7 | 1 | 19 |
| Largos OOS | 3 | 0 | 10 |
| Cortos IS | 2 | 1 | 11 |
| Cortos OOS | 1 | 0 | 5 |

De los invalidados por objetivo, 0 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | -0.248 | -0.069 | +0.011 | -0.179 a +0.208 | 99% |
| Largos OOS | +0.035 | -0.266 | +0.023 | -0.217 a +0.266 | 46% |
| Cortos IS | -0.004 | -0.091 | -0.103 | -0.308 a +0.099 | 22% |
| Cortos OOS | -0.111 | -0.181 | -0.091 | -0.341 a +0.165 | 55% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 10 | 5 (!) | 0% | -0.362 | 0.18 |
| Largos | IS | 40-60 | 40 | 28 (!) | 4% | -0.355 | 0.31 |
| Largos | IS | 60-80 | 17 | 10 (!) | 0% | +0.204 | 2.97 |
| Largos | IS | 80-100 | 6 | 3 (!) | 0% | -0.564 | 0.17 |
| Largos | OOS | 0-40 | 7 | 3 (!) | 0% | +0.434 | 9.32 |
| Largos | OOS | 40-60 | 16 | 12 (!) | 8% | +0.106 | 1.37 |
| Largos | OOS | 60-80 | 18 | 15 (!) | 0% | -0.102 | 0.72 |
| Largos | OOS | 80-100 | 2 | 0 (!) | - | - | - |
| Cortos | IS | 0-40 | 11 | 8 (!) | 12% | +0.146 | 1.46 |
| Cortos | IS | 40-60 | 29 | 20 (!) | 0% | -0.373 | 0.20 |
| Cortos | IS | 60-80 | 9 | 9 (!) | 11% | +0.381 | 2.36 |
| Cortos | IS | 80-100 | 4 | 2 (!) | 50% | +1.345 | inf |
| Cortos | OOS | 0-40 | 13 | 9 (!) | 11% | -0.224 | 0.54 |
| Cortos | OOS | 40-60 | 16 | 16 (!) | 6% | -0.206 | 0.53 |
| Cortos | OOS | 60-80 | 6 | 4 (!) | 25% | +0.450 | 4.79 |
| Cortos | OOS | 80-100 | 1 | 1 (!) | 0% | +0.190 | inf |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 49 | 32 | -0.201 |
| Largos | IS | 50% del tramo | 24 | 14 | -0.355 |
| Largos | OOS | FVG | 29 | 20 | -0.025 |
| Largos | OOS | 50% del tramo | 14 | 10 | +0.154 |
| Cortos | IS | FVG | 41 | 32 | +0.066 |
| Cortos | IS | 50% del tramo | 12 | 7 | -0.323 |
| Cortos | OOS | FVG | 19 | 18 | -0.019 |
| Cortos | OOS | 50% del tramo | 17 | 12 | -0.249 |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | -0.215 | +0.070 |
| 0.1% | -0.248 | +0.035 |
| 0.2% | -0.281 | +0.000 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 2 / 1 / -0.56 | 2 / 2 / +0.09 | 0 / 0 / - | 1 / 1 / -1.07 | 0% | 25% | 75% | 0.11 | 1.5 |
| MSFT | 4 / 3 / -0.56 | 0 / 0 / - | 0 / 0 / - | 3 / 3 / +0.04 | 17% | 67% | 17% | 0.56 | 1.8 |
| NVDA | 3 / 2 / -0.43 | 2 / 2 / -0.48 | 0 / 0 / - | 0 / 0 / - | 0% | 50% | 50% | 0.12 | 1.8 |
| GOOGL | 2 / 2 / +0.08 | 0 / 0 / - | 2 / 2 / -0.10 | 1 / 1 / -1.00 | 0% | 40% | 60% | 0.34 | 1.4 |
| AMZN | 1 / 0 / - | 1 / 1 / +1.97 | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| META | 3 / 2 / -0.46 | 3 / 2 / -0.66 | 1 / 1 / -1.18 | 1 / 1 / +0.46 | 0% | 50% | 50% | 0.16 | 3.0 |
| AMD | 4 / 3 / -0.11 | 2 / 1 / +0.53 | 3 / 3 / +0.20 | 2 / 2 / -0.78 | 0% | 22% | 78% | 0.67 | 1.6 |
| ORCL | 0 / 0 / - | 0 / 0 / - | 2 / 0 / - | 2 / 1 / +0.18 | 0% | 0% | 100% | inf | 0.0 |
| CRM | 1 / 0 / - | 2 / 0 / - | 3 / 2 / +0.88 | 2 / 2 / -0.09 | 0% | 0% | 100% | 5.97 | 0.3 |
| ADBE | 2 / 2 / -0.15 | 0 / 0 / - | 2 / 1 / -0.96 | 0 / 0 / - | 0% | 67% | 33% | 0.33 | 1.3 |
| INTC | 2 / 2 / -1.03 | 1 / 1 / -0.48 | 0 / 0 / - | 2 / 1 / -0.31 | 0% | 50% | 50% | 0.00 | 2.9 |
| NFLX | 1 / 0 / - | 1 / 0 / - | 1 / 1 / +1.84 | 0 / 0 / - | 0% | 0% | 100% | inf | 0.0 |
| JPM | 1 / 0 / - | 0 / 0 / - | 2 / 1 / -1.05 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| BAC | 5 / 2 / -0.30 | 1 / 0 / - | 1 / 1 / -0.93 | 2 / 2 / +1.13 | 20% | 0% | 80% | 1.41 | 1.8 |
| GS | 8 / 5 / -0.38 | 3 / 2 / +0.75 | 1 / 1 / +0.15 | 1 / 1 / +0.19 | 0% | 22% | 78% | 0.99 | 2.2 |
| V | 0 / 0 / - | 0 / 0 / - | 2 / 2 / +1.36 | 1 / 1 / -0.90 | 33% | 33% | 33% | 3.02 | 0.9 |
| MA | 2 / 1 / -0.16 | 0 / 0 / - | 1 / 0 / - | 2 / 1 / +0.02 | 0% | 0% | 100% | 0.11 | 0.2 |
| JNJ | 2 / 0 / - | 0 / 0 / - | 4 / 4 / -0.22 | 1 / 1 / +0.18 | 0% | 20% | 80% | 0.61 | 1.6 |
| UNH | 0 / 0 / - | 0 / 0 / - | 3 / 2 / -0.47 | 0 / 0 / - | 0% | 50% | 50% | 0.00 | 0.9 |
| PFE | 2 / 2 / -1.05 | 2 / 2 / +0.68 | 2 / 1 / -1.05 | 1 / 1 / -0.19 | 0% | 50% | 50% | 0.41 | 3.2 |
| LLY | 1 / 1 / -1.00 | 2 / 1 / -0.37 | 1 / 1 / +2.16 | 1 / 1 / +0.12 | 25% | 25% | 50% | 1.66 | 1.0 |
| MRK | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 2 / 2 / -0.32 | 0% | 50% | 50% | 0.38 | 1.0 |
| ABBV | 0 / 0 / - | 3 / 2 / -0.21 | 0 / 0 / - | 0 / 0 / - | 0% | 0% | 100% | 0.25 | 0.6 |
| WMT | 1 / 0 / - | 1 / 0 / - | 3 / 3 / -0.81 | 1 / 1 / -0.15 | 0% | 50% | 50% | 0.00 | 2.6 |
| COST | 1 / 1 / +0.53 | 1 / 0 / - | 2 / 2 / -0.26 | 0 / 0 / - | 0% | 33% | 67% | 1.01 | 0.8 |
| KO | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +0.26 | 0% | 0% | 100% | inf | 0.0 |
| PEP | 4 / 3 / +0.81 | 1 / 1 / -0.65 | 0 / 0 / - | 0 / 0 / - | 25% | 0% | 75% | 3.75 | 0.7 |
| MCD | 1 / 0 / - | 4 / 4 / -0.39 | 2 / 1 / +0.41 | 1 / 0 / - | 0% | 20% | 80% | 0.34 | 1.5 |
| NKE | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -0.04 | 2 / 1 / +2.38 | 50% | 0% | 50% | 67.12 | 0.0 |
| HD | 2 / 2 / -0.37 | 2 / 2 / +0.19 | 1 / 0 / - | 1 / 1 / -0.53 | 0% | 0% | 100% | 0.50 | 1.0 |
| DIS | 0 / 0 / - | 1 / 1 / -1.10 | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| TSLA | 3 / 2 / -0.40 | 1 / 0 / - | 2 / 2 / +0.73 | 1 / 1 / -0.23 | 20% | 20% | 60% | 1.24 | 1.0 |
| XOM | 3 / 1 / -0.74 | 3 / 2 / +0.96 | 2 / 1 / -0.65 | 1 / 1 / -0.59 | 0% | 0% | 100% | 0.96 | 1.4 |
| CVX | 2 / 2 / +0.79 | 1 / 1 / +0.64 | 2 / 1 / -0.77 | 0 / 0 / - | 0% | 0% | 100% | 2.88 | 0.8 |
| CAT | 1 / 1 / -0.29 | 0 / 0 / - | 1 / 1 / -0.49 | 0 / 0 / - | 0% | 0% | 100% | 0.00 | 0.8 |
| BA | 1 / 1 / +0.29 | 0 / 0 / - | 1 / 1 / -0.03 | 2 / 1 / -1.06 | 0% | 33% | 67% | 0.27 | 1.1 |
| LMT | 2 / 1 / +0.17 | 0 / 0 / - | 3 / 2 / +0.17 | 0 / 0 / - | 0% | 0% | 100% | 2.64 | 0.3 |
| UPS | 1 / 1 / -1.03 | 1 / 1 / -0.16 | 1 / 1 / +0.51 | 1 / 1 / -1.09 | 0% | 50% | 50% | 0.22 | 2.3 |
| VZ | 3 / 2 / -0.46 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 0% | 100% | 0.00 | 0.9 |
| NEE | 1 / 1 / +0.40 | 2 / 2 / -0.20 | 1 / 0 / - | 0 / 0 / - | 0% | 33% | 67% | 0.99 | 1.1 |

### Veredicto: diario, variante pre-registrada (MSS sobre fractal de 2 velas)

- Largos: fuera de muestra 30 trades, expectancy +0.035 R (+-0.145), en muestra -0.248 R. Practicamente IGUAL a la linea base al azar (azar +0.023 R en promedio, diferencia menor a 0.02 R): ninguna ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo.
- Cortos (solo backtest): fuera de muestra 30 trades, expectancy -0.111 R (+-0.170), en muestra -0.004 R. Practicamente IGUAL a la linea base al azar (azar -0.091 R en promedio, diferencia menor a 0.02 R): ninguna ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.

## Velas de 1 hora, regla literal (MSS sobre swing N=5)

En muestra: 2024-02-15 a 2025-10-18. Fuera de muestra: 2025-10-19 a 2026-12-01. Barras descartadas por datos faltantes o malos: 666.
Yahoo entrega 730 dias de velas de 1 hora: la division 3:2 se aplica a ese periodo; los precios se ajustan por dividendos con el factor diario de cada fecha. Las expiraciones (10 velas) son en horas; el time stop sigue siendo 7 dias habiles.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 30 | 7% | 28 (93%) (!) | 43% | 39% | 18% | +0.461 | 0.280 | 1.97 | 5.0 | -0.323 |
| LARGOS fuera de muestra | 43 | 23% | 33 (77%) | 18% | 48% | 33% | -0.063 | 0.202 | 0.88 | 7.5 | +0.256 |
| CORTOS (solo backtest) en muestra | 29 | 31% | 20 (69%) (!) | 25% | 55% | 20% | -0.238 | 0.306 | 0.67 | 9.6 | -0.384 |
| CORTOS (solo backtest) fuera de muestra | 32 | 16% | 27 (84%) (!) | 11% | 63% | 26% | -0.496 | 0.222 | 0.36 | 15.3 | +0.111 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 4029 barridos -> 2500 cancelados (cierre de vuelta mas alla del nivel) y 1456 expirados sin MSS -> 72 MSS -> 73 setups contados. Riesgo mediano: 3.2 ATR, asi que 2R pide un movimiento de unas 6.4 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 4383 barridos -> 2800 cancelados (cierre de vuelta mas alla del nivel) y 1516 expirados sin MSS -> 61 MSS -> 61 setups contados. Riesgo mediano: 2.9 ATR, asi que 2R pide un movimiento de unas 5.9 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 0 | 0 | 2 |
| Largos OOS | 2 | 0 | 8 |
| Cortos IS | 1 | 0 | 8 |
| Cortos OOS | 1 | 0 | 4 |

De los invalidados por objetivo, 0 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | +0.461 | -0.323 | +0.008 | -0.449 a +0.471 | 6% |
| Largos OOS | -0.063 | +0.256 | -0.064 | -0.464 a +0.334 | 49% |
| Cortos IS | -0.238 | -0.384 | -0.197 | -0.704 a +0.339 | 54% |
| Cortos OOS | -0.496 | +0.111 | -0.084 | -0.549 a +0.379 | 93% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 5 | 5 (!) | 40% | +0.565 | 2.40 |
| Largos | IS | 40-60 | 13 | 13 (!) | 46% | +0.555 | 2.33 |
| Largos | IS | 60-80 | 8 | 6 (!) | 17% | -0.474 | 0.40 |
| Largos | IS | 80-100 | 4 | 4 (!) | 75% | +1.425 | 6.15 |
| Largos | OOS | 0-40 | 5 | 5 (!) | 20% | -0.304 | 0.55 |
| Largos | OOS | 40-60 | 13 | 9 (!) | 11% | -0.352 | 0.45 |
| Largos | OOS | 60-80 | 17 | 11 (!) | 27% | +0.087 | 1.16 |
| Largos | OOS | 80-100 | 8 | 8 (!) | 12% | +0.205 | 1.76 |
| Cortos | IS | 0-40 | 4 | 3 (!) | 67% | +0.850 | 3.14 |
| Cortos | IS | 40-60 | 12 | 9 (!) | 11% | -0.695 | 0.25 |
| Cortos | IS | 60-80 | 10 | 7 (!) | 14% | -0.421 | 0.42 |
| Cortos | IS | 80-100 | 3 | 1 (!) | 100% | +1.888 | inf |
| Cortos | OOS | 0-40 | 4 | 3 (!) | 0% | -1.432 | 0.00 |
| Cortos | OOS | 40-60 | 12 | 11 (!) | 18% | -0.424 | 0.47 |
| Cortos | OOS | 60-80 | 12 | 9 (!) | 11% | -0.499 | 0.32 |
| Cortos | OOS | 80-100 | 4 | 4 (!) | 0% | +0.017 | 1.06 |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 22 | 21 | +0.411 |
| Largos | IS | 50% del tramo | 8 | 7 | +0.610 |
| Largos | OOS | FVG | 34 | 27 | +0.044 |
| Largos | OOS | 50% del tramo | 9 | 6 | -0.549 |
| Cortos | IS | FVG | 19 | 13 | -0.458 |
| Cortos | IS | 50% del tramo | 10 | 7 | +0.170 |
| Cortos | OOS | FVG | 20 | 18 | -0.409 |
| Cortos | OOS | 50% del tramo | 12 | 9 | -0.669 |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | +0.565 | +0.013 |
| 0.1% | +0.461 | -0.063 |
| 0.2% | +0.356 | -0.140 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 2 / 2 / -0.68 | 3 / 3 / +0.21 | 1 / 0 / - | 1 / 0 / - | 20% | 40% | 40% | 0.72 | 2.4 |
| MSFT | 0 / 0 / - | 2 / 1 / +1.91 | 3 / 3 / -0.72 | 0 / 0 / - | 25% | 50% | 25% | 0.89 | 2.2 |
| NVDA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.05 | 0% | 100% | 0% | 0.00 | 1.0 |
| GOOGL | 2 / 2 / +2.45 | 1 / 0 / - | 0 / 0 / - | 1 / 1 / -1.05 | 67% | 33% | 0% | 4.68 | 1.0 |
| AMZN | 2 / 1 / +1.90 | 1 / 1 / -1.09 | 1 / 0 / - | 1 / 0 / - | 50% | 50% | 0% | 1.75 | 1.1 |
| META | 0 / 0 / - | 1 / 1 / -1.15 | 0 / 0 / - | 2 / 2 / +0.39 | 33% | 67% | 0% | 0.84 | 1.2 |
| AMD | 0 / 0 / - | 2 / 2 / -0.56 | 1 / 0 / - | 1 / 1 / +0.00 | 0% | 67% | 33% | 0.00 | 1.1 |
| ORCL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.05 | 0% | 100% | 0% | 0.00 | 1.0 |
| CRM | 1 / 1 / +1.90 | 1 / 0 / - | 3 / 1 / -1.41 | 0 / 0 / - | 50% | 50% | 0% | 1.35 | 1.4 |
| ADBE | 2 / 2 / +1.88 | 0 / 0 / - | 1 / 1 / -1.11 | 1 / 0 / - | 67% | 33% | 0% | 3.39 | 1.1 |
| INTC | 3 / 3 / -0.01 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 33% | 67% | 0% | 0.98 | 1.0 |
| NFLX | 2 / 1 / +1.88 | 2 / 2 / +0.41 | 0 / 0 / - | 1 / 1 / +0.91 | 50% | 25% | 25% | 4.40 | 1.1 |
| JPM | 0 / 0 / - | 3 / 3 / -0.81 | 0 / 0 / - | 0 / 0 / - | 0% | 67% | 33% | 0.11 | 2.4 |
| BAC | 1 / 1 / +0.25 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 0% | 100% | inf | 0.0 |
| GS | 0 / 0 / - | 2 / 2 / -0.85 | 1 / 0 / - | 1 / 1 / -1.06 | 0% | 67% | 33% | 0.00 | 2.8 |
| V | 1 / 1 / -1.13 | 1 / 1 / +0.72 | 1 / 1 / -1.40 | 2 / 2 / +0.56 | 20% | 60% | 20% | 0.81 | 2.5 |
| MA | 0 / 0 / - | 2 / 1 / -1.10 | 1 / 1 / +1.89 | 1 / 1 / -1.12 | 33% | 67% | 0% | 0.85 | 2.2 |
| JNJ | 1 / 1 / -1.21 | 2 / 1 / +0.68 | 2 / 2 / +0.38 | 0 / 0 / - | 25% | 50% | 25% | 1.10 | 2.3 |
| UNH | 1 / 1 / +1.09 | 0 / 0 / - | 1 / 1 / -0.06 | 1 / 1 / -2.81 | 0% | 33% | 67% | 0.38 | 2.9 |
| PFE | 1 / 1 / +1.89 | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| LLY | 1 / 1 / -1.07 | 1 / 1 / +0.39 | 0 / 0 / - | 0 / 0 / - | 0% | 50% | 50% | 0.37 | 1.1 |
| MRK | 1 / 1 / -1.26 | 1 / 1 / +0.15 | 2 / 2 / -0.96 | 0 / 0 / - | 0% | 50% | 50% | 0.11 | 3.4 |
| ABBV | 1 / 1 / -1.08 | 1 / 1 / +0.35 | 1 / 0 / - | 0 / 0 / - | 0% | 50% | 50% | 0.32 | 1.1 |
| WMT | 0 / 0 / - | 2 / 2 / -1.11 | 0 / 0 / - | 3 / 2 / -0.80 | 0% | 100% | 0% | 0.00 | 3.8 |
| COST | 1 / 1 / -0.60 | 0 / 0 / - | 2 / 2 / -1.07 | 0 / 0 / - | 0% | 67% | 33% | 0.00 | 2.7 |
| KO | 1 / 1 / +1.82 | 1 / 1 / +1.89 | 0 / 0 / - | 1 / 1 / -1.12 | 67% | 33% | 0% | 3.32 | 1.1 |
| PEP | 2 / 2 / +0.40 | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 50% | 50% | 0% | 1.72 | 1.1 |
| MCD | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.19 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.2 |
| NKE | 0 / 0 / - | 2 / 2 / -0.55 | 0 / 0 / - | 2 / 2 / -0.48 | 0% | 50% | 50% | 0.06 | 2.2 |
| HD | 0 / 0 / - | 2 / 2 / +0.64 | 1 / 1 / -1.09 | 0 / 0 / - | 0% | 33% | 67% | 1.18 | 1.1 |
| DIS | 0 / 0 / - | 1 / 1 / -1.13 | 0 / 0 / - | 2 / 1 / +0.13 | 0% | 50% | 50% | 0.12 | 1.1 |
| TSLA | 0 / 0 / - | 1 / 1 / +1.93 | 1 / 1 / +1.93 | 3 / 3 / -0.49 | 40% | 20% | 40% | 2.42 | 1.0 |
| XOM | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | 1 / 1 / -1.10 | 0% | 100% | 0% | 0.00 | 1.1 |
| CVX | 2 / 2 / +0.21 | 1 / 0 / - | 1 / 1 / +1.94 | 0 / 0 / - | 67% | 33% | 0% | 2.59 | 1.5 |
| CAT | 0 / 0 / - | 2 / 2 / -0.88 | 0 / 0 / - | 2 / 2 / -1.33 | 0% | 100% | 0% | 0.00 | 4.4 |
| BA | 0 / 0 / - | 0 / 0 / - | 2 / 1 / +1.90 | 1 / 1 / +1.93 | 100% | 0% | 0% | inf | 0.0 |
| LMT | 2 / 2 / +0.00 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 50% | 50% | 1.00 | 1.1 |
| UPS | 0 / 0 / - | 1 / 0 / - | 2 / 1 / -0.71 | 2 / 2 / -0.61 | 0% | 33% | 67% | 0.00 | 1.9 |
| VZ | 0 / 0 / - | 1 / 1 / +1.95 | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| NEE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |

### Veredicto: 1 hora, regla literal (MSS sobre swing N=5)

- Largos: fuera de muestra 33 trades, expectancy -0.063 R (+-0.202), en muestra +0.461 R. Practicamente IGUAL a la linea base al azar (azar -0.064 R en promedio, diferencia menor a 0.02 R): ninguna ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- Cortos (solo backtest): fuera de muestra 27 trades, expectancy -0.496 R (+-0.222), en muestra -0.238 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.084 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.

## Velas de 1 hora, variante pre-registrada (MSS sobre fractal de 2 velas)

En muestra: 2024-02-15 a 2025-10-18. Fuera de muestra: 2025-10-19 a 2026-12-01. Barras descartadas por datos faltantes o malos: 666.
Yahoo entrega 730 dias de velas de 1 hora: la division 3:2 se aplica a ese periodo; los precios se ajustan por dividendos con el factor diario de cada fecha. Las expiraciones (10 velas) son en horas; el time stop sigue siendo 7 dias habiles.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 304 | 26% | 226 (74%) | 25% | 50% | 25% | +0.003 | 0.127 | 1.00 | 34.9 | -0.013 |
| LARGOS fuera de muestra | 224 | 26% | 165 (74%) | 19% | 56% | 25% | -0.160 | 0.116 | 0.77 | 39.9 | -0.055 |
| CORTOS (solo backtest) en muestra | 280 | 27% | 205 (73%) | 20% | 59% | 22% | -0.233 | 0.096 | 0.68 | 64.0 | -0.207 |
| CORTOS (solo backtest) fuera de muestra | 196 | 19% | 158 (81%) | 22% | 57% | 22% | -0.125 | 0.110 | 0.81 | 30.9 | -0.171 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 3680 barridos -> 2265 cancelados (cierre de vuelta mas alla del nivel) y 887 expirados sin MSS -> 527 MSS -> 528 setups contados. Riesgo mediano: 2.9 ATR, asi que 2R pide un movimiento de unas 5.9 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 4023 barridos -> 2551 cancelados (cierre de vuelta mas alla del nivel) y 991 expirados sin MSS -> 477 MSS -> 476 setups contados. Riesgo mediano: 2.9 ATR, asi que 2R pide un movimiento de unas 5.8 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 26 | 0 | 52 |
| Largos OOS | 14 | 2 | 43 |
| Cortos IS | 17 | 1 | 57 |
| Cortos OOS | 10 | 3 | 25 |

De los invalidados por objetivo, 3 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | +0.003 | -0.013 | +0.020 | -0.135 a +0.182 | 56% |
| Largos OOS | -0.160 | -0.055 | -0.052 | -0.236 a +0.134 | 84% |
| Cortos IS | -0.233 | -0.207 | -0.239 | -0.401 a -0.077 | 46% |
| Cortos OOS | -0.125 | -0.171 | -0.141 | -0.309 a +0.043 | 42% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 50 | 36 | 22% | +0.060 | 1.09 |
| Largos | IS | 40-60 | 110 | 85 | 28% | +0.016 | 1.02 |
| Largos | IS | 60-80 | 114 | 80 | 25% | -0.090 | 0.86 |
| Largos | IS | 80-100 | 30 | 25 (!) | 20% | +0.173 | 1.35 |
| Largos | OOS | 0-40 | 40 | 31 | 19% | -0.326 | 0.58 |
| Largos | OOS | 40-60 | 75 | 49 | 22% | -0.149 | 0.81 |
| Largos | OOS | 60-80 | 76 | 59 | 19% | -0.185 | 0.73 |
| Largos | OOS | 80-100 | 33 | 26 (!) | 12% | +0.075 | 1.19 |
| Cortos | IS | 0-40 | 57 | 36 | 31% | -0.062 | 0.91 |
| Cortos | IS | 40-60 | 104 | 76 | 21% | -0.276 | 0.65 |
| Cortos | IS | 60-80 | 97 | 76 | 14% | -0.242 | 0.65 |
| Cortos | IS | 80-100 | 22 | 17 (!) | 12% | -0.358 | 0.46 |
| Cortos | OOS | 0-40 | 25 | 20 (!) | 25% | -0.280 | 0.64 |
| Cortos | OOS | 40-60 | 86 | 65 | 22% | -0.141 | 0.80 |
| Cortos | OOS | 60-80 | 69 | 59 | 22% | -0.067 | 0.89 |
| Cortos | OOS | 80-100 | 16 | 14 (!) | 14% | -0.077 | 0.85 |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 208 | 167 | +0.153 |
| Largos | IS | 50% del tramo | 96 | 59 | -0.422 |
| Largos | OOS | FVG | 162 | 125 | -0.196 |
| Largos | OOS | 50% del tramo | 62 | 40 | -0.047 |
| Cortos | IS | FVG | 190 | 153 | -0.258 |
| Cortos | IS | 50% del tramo | 90 | 52 | -0.157 |
| Cortos | OOS | FVG | 133 | 117 | -0.046 |
| Cortos | OOS | 50% del tramo | 63 | 41 | -0.352 |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | +0.105 | -0.071 |
| 0.1% | +0.003 | -0.160 |
| 0.2% | -0.099 | -0.249 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 7 / 5 / +0.72 | 6 / 6 / +0.12 | 6 / 3 / -1.11 | 7 / 5 / -0.03 | 26% | 63% | 11% | 1.06 | 7.0 |
| MSFT | 5 / 3 / -0.28 | 6 / 3 / +0.45 | 12 / 12 / -0.75 | 3 / 3 / -1.04 | 10% | 76% | 14% | 0.34 | 13.4 |
| NVDA | 11 / 8 / +0.86 | 1 / 0 / - | 7 / 6 / -0.18 | 7 / 5 / +0.07 | 26% | 42% | 32% | 1.79 | 2.3 |
| GOOGL | 7 / 3 / +0.25 | 4 / 3 / -0.84 | 3 / 0 / - | 9 / 7 / -0.41 | 15% | 77% | 8% | 0.57 | 7.3 |
| AMZN | 9 / 6 / +0.02 | 7 / 5 / +0.42 | 14 / 8 / -0.51 | 4 / 2 / +2.01 | 33% | 57% | 10% | 1.17 | 4.9 |
| META | 10 / 7 / +0.10 | 7 / 5 / -0.50 | 8 / 6 / -0.16 | 4 / 3 / +0.03 | 14% | 52% | 33% | 0.80 | 6.9 |
| AMD | 6 / 3 / -0.05 | 5 / 3 / +0.28 | 12 / 10 / +0.27 | 4 / 3 / +0.46 | 32% | 47% | 21% | 1.51 | 4.6 |
| ORCL | 6 / 6 / +0.15 | 6 / 4 / -0.99 | 7 / 6 / -0.25 | 7 / 4 / +1.22 | 30% | 50% | 20% | 1.02 | 5.3 |
| CRM | 7 / 5 / +0.46 | 5 / 2 / -1.06 | 9 / 5 / -0.58 | 2 / 2 / +0.45 | 21% | 57% | 21% | 0.80 | 4.7 |
| ADBE | 6 / 5 / +0.08 | 5 / 5 / -0.08 | 8 / 6 / +0.82 | 8 / 7 / -0.16 | 30% | 48% | 22% | 1.31 | 5.1 |
| INTC | 7 / 7 / +0.25 | 6 / 5 / -1.50 | 10 / 5 / -0.83 | 4 / 4 / -0.71 | 19% | 71% | 10% | 0.39 | 17.7 |
| NFLX | 12 / 7 / +0.31 | 4 / 4 / -0.73 | 4 / 4 / -0.37 | 4 / 3 / +0.02 | 22% | 50% | 28% | 0.84 | 5.5 |
| JPM | 7 / 4 / -0.33 | 8 / 6 / -0.28 | 6 / 5 / +0.01 | 8 / 7 / -0.89 | 18% | 73% | 9% | 0.50 | 10.1 |
| BAC | 8 / 5 / -0.01 | 5 / 1 / -1.22 | 5 / 4 / -0.41 | 2 / 2 / +0.44 | 17% | 58% | 25% | 0.71 | 4.2 |
| GS | 7 / 3 / +0.44 | 2 / 2 / -0.85 | 9 / 6 / -0.38 | 8 / 5 / -0.63 | 12% | 56% | 31% | 0.46 | 7.0 |
| V | 6 / 4 / +0.01 | 9 / 6 / +0.04 | 7 / 7 / -0.50 | 4 / 4 / +0.24 | 19% | 52% | 29% | 0.83 | 5.3 |
| MA | 9 / 5 / +0.19 | 5 / 3 / -0.54 | 5 / 4 / +1.09 | 7 / 6 / -0.00 | 28% | 50% | 22% | 1.36 | 6.3 |
| JNJ | 7 / 6 / -0.88 | 5 / 2 / +1.45 | 6 / 4 / -0.38 | 3 / 3 / -0.22 | 20% | 67% | 13% | 0.62 | 8.6 |
| UNH | 10 / 9 / +0.08 | 6 / 4 / -1.65 | 9 / 6 / +0.78 | 4 / 4 / -1.21 | 17% | 52% | 30% | 0.69 | 14.9 |
| PFE | 8 / 5 / +0.07 | 5 / 3 / -0.06 | 5 / 5 / +0.42 | 7 / 6 / -0.37 | 26% | 53% | 21% | 1.01 | 5.3 |
| LLY | 10 / 9 / +0.15 | 2 / 2 / +0.44 | 6 / 4 / -0.74 | 5 / 4 / -0.76 | 16% | 63% | 21% | 0.75 | 12.6 |
| MRK | 4 / 3 / -0.14 | 5 / 5 / -0.27 | 7 / 4 / +0.58 | 2 / 2 / +0.77 | 29% | 36% | 36% | 1.30 | 2.9 |
| ABBV | 4 / 2 / -1.13 | 5 / 4 / -0.07 | 7 / 4 / -0.24 | 5 / 4 / -0.12 | 21% | 50% | 29% | 0.60 | 6.6 |
| WMT | 11 / 5 / +0.78 | 10 / 8 / -0.38 | 6 / 5 / -0.75 | 5 / 3 / -0.89 | 14% | 57% | 29% | 0.62 | 7.3 |
| COST | 9 / 7 / +1.06 | 3 / 2 / +0.20 | 4 / 3 / -1.10 | 4 / 4 / -1.12 | 25% | 50% | 25% | 1.01 | 6.2 |
| KO | 8 / 8 / +0.02 | 5 / 4 / +1.18 | 4 / 3 / +0.52 | 5 / 2 / -1.11 | 41% | 47% | 12% | 1.45 | 2.9 |
| PEP | 7 / 7 / -0.02 | 3 / 2 / -0.67 | 5 / 2 / -1.12 | 4 / 3 / +2.00 | 36% | 36% | 29% | 1.31 | 3.5 |
| MCD | 8 / 7 / +0.45 | 9 / 6 / -0.92 | 8 / 8 / -0.77 | 4 / 3 / -0.43 | 12% | 62% | 25% | 0.47 | 9.8 |
| NKE | 4 / 3 / -5.83 | 4 / 4 / -0.88 | 5 / 2 / -0.29 | 8 / 8 / +0.88 | 12% | 47% | 41% | 0.44 | 20.1 |
| HD | 11 / 8 / -0.13 | 7 / 5 / -0.40 | 8 / 5 / -0.97 | 4 / 2 / +0.89 | 10% | 55% | 35% | 0.59 | 7.6 |
| DIS | 7 / 6 / -0.05 | 3 / 3 / -0.97 | 2 / 2 / -0.84 | 7 / 5 / +0.14 | 12% | 62% | 25% | 0.63 | 4.7 |
| TSLA | 9 / 9 / -0.49 | 4 / 3 / +0.93 | 10 / 6 / -0.14 | 6 / 6 / +1.31 | 33% | 50% | 17% | 1.44 | 6.6 |
| XOM | 5 / 3 / -0.76 | 4 / 3 / +0.81 | 8 / 6 / -0.47 | 6 / 5 / -1.08 | 18% | 71% | 12% | 0.42 | 12.1 |
| CVX | 8 / 7 / -0.02 | 12 / 8 / +0.15 | 6 / 4 / +0.59 | 2 / 2 / +0.35 | 33% | 52% | 14% | 1.35 | 4.2 |
| CAT | 9 / 8 / +0.83 | 10 / 9 / -0.39 | 7 / 6 / +0.37 | 4 / 4 / -1.19 | 19% | 44% | 37% | 1.04 | 8.3 |
| BA | 7 / 5 / -0.56 | 5 / 4 / -0.34 | 10 / 9 / -0.38 | 3 / 3 / +0.59 | 24% | 71% | 5% | 0.64 | 8.2 |
| LMT | 11 / 9 / -0.24 | 5 / 3 / +1.87 | 2 / 2 / -1.22 | 4 / 4 / -0.34 | 22% | 56% | 22% | 0.97 | 7.7 |
| UPS | 4 / 3 / -0.12 | 5 / 4 / +2.29 | 8 / 7 / +0.35 | 5 / 4 / -0.61 | 28% | 33% | 39% | 2.06 | 4.0 |
| VZ | 7 / 6 / -0.25 | 8 / 7 / -0.12 | 8 / 5 / -0.47 | 3 / 3 / -1.00 | 10% | 52% | 38% | 0.43 | 7.6 |
| NEE | 6 / 5 / -0.41 | 8 / 7 / -0.19 | 7 / 6 / -0.27 | 4 / 2 / -1.18 | 10% | 55% | 35% | 0.44 | 8.3 |

### Veredicto: 1 hora, variante pre-registrada (MSS sobre fractal de 2 velas)

- Largos: fuera de muestra 165 trades, expectancy -0.160 R (+-0.116), en muestra +0.003 R. NO supera a la linea base al azar (azar -0.052 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- Cortos (solo backtest): fuera de muestra 158 trades, expectancy -0.125 R (+-0.110), en muestra -0.233 R. Practicamente IGUAL a la linea base al azar (azar -0.141 R en promedio, diferencia menor a 0.02 R): ninguna ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.

## Limitaciones

- Sesgo de supervivencia: las 40 acciones se eligieron hoy entre las grandes y liquidas; las que quebraron o salieron del indice no estan.
- Velas OHLC: dentro de una vela no se sabe el orden de los precios. Se resuelve siempre en contra de la estrategia (stop antes que objetivo; entrada y objetivo en la misma vela = invalidado).
- Precios ajustados de Yahoo (fuente gratuita, no oficial): un dividendo ajustado cambia levemente los niveles historicos respecto de lo que se veia ese dia.
- Llenado de limites: se supone lleno al tocar el precio; en la realidad un toque exacto puede no llenar (sesgo a favor de la estrategia).
- Un setup por simbolo a la vez y sin limite de capital entre simbolos: no es una simulacion de cartera.
- Q es una puntuacion propia y transparente, fijada antes de los resultados; no es la de ningun indicador comercial.
