# Backtest: barrido de liquidez -> MSS -> entrada limite, acciones de EE. UU.

Generado por `python3 trader-analyst/sweep_stocks.py` (solo libreria estandar, nunca coloca ordenes ni toca trader-broker). Datos hasta el cierre del 2026-12-01 (la fuente de cada seccion se indica en ella). Costos: 0.10% por lado (comision 0.05% + slippage 0.05%). Semilla de la linea base: 20261202.

Parametros (fijados antes de correr el fuera de muestra, no se ajustaron despues): swings N=5, barrido expira a 10 velas, MSS sobre el ultimo swing contrario formado tras el barrido, entrada limite en el FVG de la vela de desplazamiento o 50% del tramo, stop = extremo del barrido -/+ 0.25 ATR(14), objetivo 2R, orden expira a 10 velas, time stop al dia habil 7, un setup por simbolo a la vez.

Simbolos (40): AAPL, MSFT, NVDA, GOOGL, AMZN, META, AMD, ORCL, CRM, ADBE, INTC, NFLX, JPM, BAC, GS, V, MA, JNJ, UNH, PFE, LLY, MRK, ABBV, WMT, COST, KO, PEP, MCD, NKE, HD, DIS, TSLA, XOM, CVX, CAT, BA, LMT, UPS, VZ, NEE.

## Resumen

Largos = lo unico operable en Fintual; cortos solo en el backtest. Expectancy neta de costos. (!) = menos de 30 trades.

| Velas | Regla | Lado | Periodo | Setups | Trades | Expect. R | Azar (1er sorteo) R | Azar promedio R | Sorteos >= estrategia |
|---|---|---|---|---|---|---|---|---|---|
| 5 minutos | literal N=5 | Largos | en muestra | 15 | 9 (!) | -0.865 | -1.071 | -0.248 | 85% |
| 5 minutos | literal N=5 | Largos | FUERA de muestra | 14 | 12 (!) | -0.888 | -0.353 | -0.334 | 85% |
| 5 minutos | literal N=5 | Cortos | en muestra | 12 | 7 (!) | +0.209 | -0.613 | -0.424 | 19% |
| 5 minutos | literal N=5 | Cortos | FUERA de muestra | 9 | 5 (!) | -1.184 | -0.826 | -0.619 | 78% |
| 5 minutos | fractal 2 | Largos | en muestra | 161 | 102 | -0.757 | -0.520 | -0.418 | 94% |
| 5 minutos | fractal 2 | Largos | FUERA de muestra | 115 | 81 | -0.871 | -0.331 | -0.459 | 96% |
| 5 minutos | fractal 2 | Cortos | en muestra | 186 | 116 | -0.678 | -0.635 | -0.483 | 83% |
| 5 minutos | fractal 2 | Cortos | FUERA de muestra | 112 | 71 | -0.794 | -0.690 | -0.460 | 89% |
| 15 minutos | literal N=5 | Largos | en muestra | 3 | 2 (!) | +0.003 | +1.742 | -0.117 | 54% |
| 15 minutos | literal N=5 | Largos | FUERA de muestra | 2 | 1 (!) | -1.084 | -0.113 | +0.160 | 62% |
| 15 minutos | literal N=5 | Cortos | en muestra | 4 | 2 (!) | -1.078 | +0.397 | -0.415 | 57% |
| 15 minutos | literal N=5 | Cortos | FUERA de muestra | 2 | 0 (!) | - | - | - | - |
| 15 minutos | fractal 2 | Largos | en muestra | 48 | 30 | +0.161 | -0.162 | -0.075 | 24% |
| 15 minutos | fractal 2 | Largos | FUERA de muestra | 27 | 15 (!) | -0.392 | +0.137 | -0.075 | 78% |
| 15 minutos | fractal 2 | Cortos | en muestra | 45 | 26 (!) | -0.122 | +0.389 | -0.310 | 26% |
| 15 minutos | fractal 2 | Cortos | FUERA de muestra | 27 | 16 (!) | -0.531 | -0.542 | -0.163 | 81% |
| 30 minutos | literal N=5 | Largos | en muestra | 1 | 1 (!) | -1.087 | +1.927 | +0.570 | 81% |
| 30 minutos | literal N=5 | Largos | FUERA de muestra | 0 | 0 (!) | - | - | - | - |
| 30 minutos | literal N=5 | Cortos | en muestra | 3 | 2 (!) | +0.960 | -1.168 | -0.435 | 5% |
| 30 minutos | literal N=5 | Cortos | FUERA de muestra | 3 | 3 (!) | +0.957 | +0.515 | +0.107 | 12% |
| 30 minutos | fractal 2 | Largos | en muestra | 20 | 13 (!) | +0.569 | +0.388 | +0.282 | 23% |
| 30 minutos | fractal 2 | Largos | FUERA de muestra | 10 | 6 (!) | -0.726 | +0.277 | -0.320 | 73% |
| 30 minutos | fractal 2 | Cortos | en muestra | 22 | 15 (!) | -0.887 | -0.082 | -0.328 | 97% |
| 30 minutos | fractal 2 | Cortos | FUERA de muestra | 15 | 12 (!) | +0.908 | -0.591 | -0.020 | 1% |

### Veredicto general (largos fuera de muestra, lo operable en Fintual)

- 5 minutos, regla literal (MSS sobre swing N=5): fuera de muestra 12 trades, expectancy -0.888 R (+-0.518), en muestra -0.865 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.334 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- 5 minutos, variante pre-registrada (MSS sobre fractal de 2 velas): fuera de muestra 81 trades, expectancy -0.871 R (+-0.293), en muestra -0.757 R. NO supera a la linea base al azar (azar -0.459 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- 15 minutos, regla literal (MSS sobre swing N=5): fuera de muestra 1 trades, expectancy -1.084 R (+--), en muestra +0.003 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar +0.160 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- 15 minutos, variante pre-registrada (MSS sobre fractal de 2 velas): fuera de muestra 15 trades, expectancy -0.392 R (+-0.372), en muestra +0.161 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.075 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- 30 minutos, regla literal (MSS sobre swing N=5): sin trades fuera de muestra.
- 30 minutos, variante pre-registrada (MSS sobre fractal de 2 velas): fuera de muestra 6 trades, expectancy -0.726 R (+-0.429), en muestra +0.569 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.320 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.

## Velas de 5 minutos, regla literal (MSS sobre swing N=5)

En muestra: 2026-09-11 a 2026-10-28. Fuera de muestra: 2026-10-29 a 2026-12-01. Barras descartadas por datos faltantes o malos: 52.
Velas de 5 minutos de Yahoo (60d), solo la sesion regular (9:30 a 16:00 de Nueva York). Las primeras 200 velas son calentamiento (EMA200) y el resto se parte 3:2 en el tiempo. Mismas reglas y parametros que en diario: las expiraciones (10 velas) son de 5 minutos; el time stop sigue siendo 7 dias habiles. Precios ajustados por dividendos con el factor diario de cada fecha.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 15 | 40% | 9 (60%) (!) | 11% | 78% | 11% | -0.865 | 0.440 | 0.25 | 10.3 | -1.071 |
| LARGOS fuera de muestra | 14 | 14% | 12 (86%) (!) | 25% | 75% | 0% | -0.888 | 0.518 | 0.34 | 14.3 | -0.353 |
| CORTOS (solo backtest) en muestra | 12 | 42% | 7 (58%) (!) | 43% | 57% | 0% | +0.209 | 0.908 | 1.25 | 5.9 | -0.613 |
| CORTOS (solo backtest) fuera de muestra | 9 | 44% | 5 (56%) (!) | 60% | 40% | 0% | -1.184 | 2.472 | 0.54 | 10.1 | -0.826 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 3230 barridos -> 2213 cancelados (cierre de vuelta mas alla del nivel) y 980 expirados sin MSS -> 29 MSS -> 29 setups contados. Riesgo mediano: 2.8 ATR, asi que 2R pide un movimiento de unas 5.6 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 3105 barridos -> 2063 cancelados (cierre de vuelta mas alla del nivel) y 1016 expirados sin MSS -> 21 MSS -> 21 setups contados. Riesgo mediano: 2.8 ATR, asi que 2R pide un movimiento de unas 5.6 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 1 | 0 | 5 |
| Largos OOS | 0 | 0 | 2 |
| Cortos IS | 1 | 1 | 3 |
| Cortos OOS | 0 | 1 | 3 |

De los invalidados por objetivo, 0 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | -0.865 | -1.071 | -0.248 | -1.203 a +0.701 | 85% |
| Largos OOS | -0.888 | -0.353 | -0.334 | -1.254 a +0.615 | 85% |
| Cortos IS | +0.209 | -0.613 | -0.424 | -1.600 a +0.768 | 19% |
| Cortos OOS | -1.184 | -0.826 | -0.619 | -1.928 a +0.840 | 78% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 1 | 1 (!) | 0% | -1.804 | 0.00 |
| Largos | IS | 40-60 | 6 | 3 (!) | 33% | -0.303 | 0.64 |
| Largos | IS | 60-80 | 6 | 3 (!) | 0% | -1.621 | 0.00 |
| Largos | IS | 80-100 | 2 | 2 (!) | 0% | -0.105 | 0.81 |
| Largos | OOS | 0-40 | 1 | 0 (!) | - | - | - |
| Largos | OOS | 40-60 | 5 | 4 (!) | 0% | -2.232 | 0.00 |
| Largos | OOS | 60-80 | 8 | 8 (!) | 38% | -0.216 | 0.76 |
| Largos | OOS | 80-100 | 0 | 0 (!) | - | - | - |
| Cortos | IS | 0-40 | 1 | 0 (!) | - | - | - |
| Cortos | IS | 40-60 | 6 | 3 (!) | 33% | -0.898 | 0.23 |
| Cortos | IS | 60-80 | 4 | 3 (!) | 33% | +0.748 | 1.94 |
| Cortos | IS | 80-100 | 1 | 1 (!) | 100% | +1.917 | inf |
| Cortos | OOS | 0-40 | 2 | 1 (!) | 0% | -10.129 | 0.00 |
| Cortos | OOS | 40-60 | 1 | 1 (!) | 100% | +3.490 | inf |
| Cortos | OOS | 60-80 | 4 | 3 (!) | 67% | +0.240 | 1.25 |
| Cortos | OOS | 80-100 | 2 | 0 (!) | - | - | - |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 11 | 6 | -0.834 |
| Largos | IS | 50% del tramo | 4 | 3 | -0.927 |
| Largos | OOS | FVG | 11 | 10 | -0.964 |
| Largos | OOS | 50% del tramo | 3 | 2 | -0.508 |
| Cortos | IS | FVG | 7 | 5 | +0.377 |
| Cortos | IS | 50% del tramo | 5 | 2 | -0.210 |
| Cortos | OOS | FVG | 6 | 3 | +0.240 |
| Cortos | OOS | 50% del tramo | 3 | 2 | -3.319 |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | -0.422 | -0.504 |
| 0.1% | -0.865 | -0.888 |
| 0.2% | -1.308 | -1.272 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 0 / 0 / - | 1 / 1 / -1.66 | 1 / 0 / - | 1 / 0 / - | 0% | 100% | 0% | 0.00 | 1.7 |
| MSFT | 1 / 1 / +1.65 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| NVDA | 1 / 1 / -1.80 | 0 / 0 / - | 1 / 0 / - | 1 / 0 / - | 0% | 100% | 0% | 0.00 | 1.8 |
| GOOGL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| AMZN | 1 / 1 / -1.37 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.4 |
| META | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -2.05 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 2.1 |
| AMD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ORCL | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CRM | 0 / 0 / - | 1 / 1 / -1.31 | 0 / 0 / - | 1 / 1 / +1.70 | 50% | 50% | 0% | 1.29 | 1.3 |
| ADBE | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +1.92 | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| INTC | 2 / 1 / -1.11 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| NFLX | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| JPM | 0 / 0 / - | 1 / 1 / -1.91 | 1 / 1 / -1.19 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 3.1 |
| BAC | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| GS | 0 / 0 / - | 1 / 1 / +1.74 | 2 / 2 / +1.72 | 0 / 0 / - | 67% | 33% | 0% | 5.29 | 1.2 |
| V | 2 / 1 / -1.12 | 0 / 0 / - | 1 / 0 / - | 1 / 1 / -2.84 | 0% | 100% | 0% | 0.00 | 4.0 |
| MA | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +1.86 | 100% | 0% | 0% | inf | 0.0 |
| JNJ | 2 / 1 / -1.19 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.2 |
| UNH | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +3.49 | 100% | 0% | 0% | inf | 0.0 |
| PFE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| LLY | 1 / 1 / +0.90 | 4 / 4 / -0.44 | 0 / 0 / - | 0 / 0 / - | 20% | 60% | 20% | 0.76 | 2.4 |
| MRK | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ABBV | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.43 | 1 / 0 / - | 0% | 100% | 0% | 0.00 | 1.4 |
| WMT | 1 / 1 / -2.62 | 2 / 2 / -0.46 | 1 / 1 / +0.79 | 0 / 0 / - | 50% | 50% | 0% | 0.49 | 3.5 |
| COST | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -10.13 | 0% | 100% | 0% | 0.00 | 10.1 |
| KO | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| PEP | 0 / 0 / - | 1 / 1 / -3.72 | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 3.7 |
| MCD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NKE | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| HD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| DIS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| TSLA | 0 / 0 / - | 1 / 1 / -1.15 | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| XOM | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CVX | 2 / 1 / -1.12 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| CAT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| LMT | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| UPS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| VZ | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NEE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | - | - | - | - | 0.0 |

### Veredicto: 5 minutos, regla literal (MSS sobre swing N=5)

- Largos: fuera de muestra 12 trades, expectancy -0.888 R (+-0.518), en muestra -0.865 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.334 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- Cortos (solo backtest): fuera de muestra 5 trades, expectancy -1.184 R (+-2.472), en muestra +0.209 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.619 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.

## Velas de 5 minutos, variante pre-registrada (MSS sobre fractal de 2 velas)

En muestra: 2026-09-11 a 2026-10-28. Fuera de muestra: 2026-10-29 a 2026-12-01. Barras descartadas por datos faltantes o malos: 52.
Velas de 5 minutos de Yahoo (60d), solo la sesion regular (9:30 a 16:00 de Nueva York). Las primeras 200 velas son calentamiento (EMA200) y el resto se parte 3:2 en el tiempo. Mismas reglas y parametros que en diario: las expiraciones (10 velas) son de 5 minutos; el time stop sigue siendo 7 dias habiles. Precios ajustados por dividendos con el factor diario de cada fecha.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 161 | 37% | 102 (63%) | 32% | 67% | 1% | -0.757 | 0.275 | 0.45 | 88.3 | -0.520 |
| LARGOS fuera de muestra | 115 | 30% | 81 (70%) | 27% | 70% | 2% | -0.871 | 0.293 | 0.36 | 74.6 | -0.331 |
| CORTOS (solo backtest) en muestra | 186 | 38% | 116 (62%) | 28% | 71% | 2% | -0.678 | 0.234 | 0.46 | 79.5 | -0.635 |
| CORTOS (solo backtest) fuera de muestra | 112 | 37% | 71 (63%) | 28% | 72% | 0% | -0.794 | 0.254 | 0.40 | 56.4 | -0.690 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 2942 barridos -> 2011 cancelados (cierre de vuelta mas alla del nivel) y 649 expirados sin MSS -> 274 MSS -> 276 setups contados. Riesgo mediano: 2.3 ATR, asi que 2R pide un movimiento de unas 4.6 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 2825 barridos -> 1837 cancelados (cierre de vuelta mas alla del nivel) y 685 expirados sin MSS -> 298 MSS -> 298 setups contados. Riesgo mediano: 2.4 ATR, asi que 2R pide un movimiento de unas 4.9 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 12 | 4 | 43 |
| Largos OOS | 14 | 2 | 18 |
| Cortos IS | 20 | 6 | 44 |
| Cortos OOS | 12 | 1 | 28 |

De los invalidados por objetivo, 3 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | -0.757 | -0.520 | -0.418 | -0.771 a -0.085 | 94% |
| Largos OOS | -0.871 | -0.331 | -0.459 | -0.855 a -0.075 | 96% |
| Cortos IS | -0.678 | -0.635 | -0.483 | -0.823 a -0.158 | 83% |
| Cortos OOS | -0.794 | -0.690 | -0.460 | -0.917 a -0.006 | 89% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 34 | 22 (!) | 32% | -0.534 | 0.52 |
| Largos | IS | 40-60 | 69 | 46 | 28% | -1.138 | 0.30 |
| Largos | IS | 60-80 | 46 | 25 (!) | 36% | -0.690 | 0.52 |
| Largos | IS | 80-100 | 12 | 9 (!) | 44% | +0.465 | 1.88 |
| Largos | OOS | 0-40 | 27 | 17 (!) | 35% | -1.598 | 0.23 |
| Largos | OOS | 40-60 | 50 | 32 | 16% | -1.118 | 0.22 |
| Largos | OOS | 60-80 | 33 | 27 (!) | 30% | -0.475 | 0.53 |
| Largos | OOS | 80-100 | 5 | 5 (!) | 60% | +1.034 | 5.68 |
| Cortos | IS | 0-40 | 36 | 18 (!) | 22% | -1.166 | 0.19 |
| Cortos | IS | 40-60 | 78 | 43 | 30% | -0.904 | 0.35 |
| Cortos | IS | 60-80 | 60 | 46 | 24% | -0.466 | 0.60 |
| Cortos | IS | 80-100 | 12 | 9 (!) | 44% | +0.294 | 1.37 |
| Cortos | OOS | 0-40 | 38 | 27 (!) | 22% | -1.357 | 0.20 |
| Cortos | OOS | 40-60 | 34 | 19 (!) | 21% | -0.649 | 0.45 |
| Cortos | OOS | 60-80 | 33 | 23 (!) | 43% | -0.223 | 0.78 |
| Cortos | OOS | 80-100 | 7 | 2 (!) | 0% | -1.140 | 0.00 |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 98 | 65 | -0.350 |
| Largos | IS | 50% del tramo | 63 | 37 | -1.470 |
| Largos | OOS | FVG | 65 | 52 | -0.500 |
| Largos | OOS | 50% del tramo | 50 | 29 | -1.537 |
| Cortos | IS | FVG | 103 | 76 | -0.523 |
| Cortos | IS | 50% del tramo | 83 | 40 | -0.972 |
| Cortos | OOS | FVG | 63 | 42 | -0.471 |
| Cortos | OOS | 50% del tramo | 49 | 29 | -1.262 |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | -0.278 | -0.403 |
| 0.1% | -0.757 | -0.871 |
| 0.2% | -1.236 | -1.339 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 8 / 5 / -0.99 | 5 / 3 / -1.53 | 6 / 1 / -1.82 | 6 / 4 / -1.56 | 8% | 92% | 0% | 0.08 | 17.6 |
| MSFT | 5 / 2 / +0.05 | 3 / 2 / +0.08 | 6 / 3 / -1.44 | 4 / 3 / -1.75 | 20% | 80% | 0% | 0.25 | 10.8 |
| NVDA | 10 / 9 / -1.21 | 2 / 2 / -1.12 | 7 / 4 / +0.28 | 2 / 0 / - | 27% | 73% | 0% | 0.34 | 16.3 |
| GOOGL | 5 / 4 / -5.87 | 1 / 0 / - | 3 / 1 / +1.30 | 2 / 1 / +1.94 | 33% | 67% | 0% | 0.14 | 22.2 |
| AMZN | 7 / 5 / -0.79 | 2 / 2 / +0.51 | 4 / 2 / -1.48 | 5 / 3 / -1.52 | 25% | 75% | 0% | 0.33 | 11.5 |
| META | 6 / 5 / -0.81 | 2 / 1 / -1.15 | 5 / 2 / -1.59 | 1 / 1 / +2.61 | 22% | 78% | 0% | 0.44 | 10.3 |
| AMD | 4 / 3 / -3.22 | 4 / 1 / +1.69 | 6 / 5 / -1.36 | 5 / 3 / -1.91 | 33% | 67% | 0% | 0.24 | 20.5 |
| ORCL | 6 / 4 / -0.43 | 3 / 2 / -1.18 | 6 / 3 / -0.76 | 1 / 1 / -0.22 | 10% | 80% | 10% | 0.25 | 6.9 |
| CRM | 3 / 2 / +0.17 | 2 / 2 / -1.20 | 5 / 3 / -0.50 | 5 / 3 / +0.71 | 40% | 60% | 0% | 0.84 | 5.5 |
| ADBE | 4 / 2 / +1.26 | 4 / 2 / -1.25 | 4 / 3 / -0.76 | 4 / 4 / -0.56 | 36% | 64% | 0% | 0.58 | 7.0 |
| INTC | 5 / 2 / +0.22 | 4 / 1 / -1.14 | 4 / 1 / -1.16 | 1 / 1 / -1.14 | 20% | 80% | 0% | 0.34 | 3.0 |
| NFLX | 1 / 1 / -1.29 | 3 / 2 / +0.01 | 6 / 5 / +3.51 | 4 / 4 / +0.27 | 50% | 50% | 0% | 3.21 | 6.5 |
| JPM | 4 / 3 / -1.98 | 3 / 2 / -1.50 | 5 / 4 / -0.47 | 2 / 0 / - | 11% | 89% | 0% | 0.14 | 10.8 |
| BAC | 4 / 3 / -1.22 | 1 / 1 / -1.30 | 8 / 6 / -0.78 | 1 / 0 / - | 20% | 80% | 0% | 0.26 | 10.4 |
| GS | 2 / 1 / -1.83 | 6 / 6 / +0.21 | 4 / 4 / -1.25 | 1 / 0 / - | 27% | 64% | 9% | 0.49 | 7.3 |
| V | 4 / 1 / -1.12 | 2 / 2 / -0.06 | 5 / 3 / -1.55 | 3 / 2 / -0.81 | 25% | 75% | 0% | 0.37 | 8.7 |
| MA | 2 / 0 / - | 2 / 0 / - | 3 / 1 / -1.18 | 5 / 2 / +0.38 | 33% | 67% | 0% | 0.84 | 2.7 |
| JNJ | 8 / 5 / -0.48 | 2 / 2 / -1.91 | 6 / 3 / +0.07 | 1 / 0 / - | 30% | 70% | 0% | 0.61 | 9.5 |
| UNH | 5 / 4 / +0.17 | 4 / 2 / -1.40 | 6 / 6 / -1.49 | 6 / 5 / -0.66 | 18% | 82% | 0% | 0.31 | 14.4 |
| PFE | 3 / 2 / -4.01 | 1 / 1 / -1.53 | 2 / 2 / -1.25 | 1 / 0 / - | 0% | 100% | 0% | 0.00 | 12.0 |
| LLY | 5 / 3 / -0.49 | 5 / 4 / -0.44 | 3 / 2 / -1.85 | 1 / 0 / - | 11% | 78% | 11% | 0.28 | 6.9 |
| MRK | 2 / 1 / +1.71 | 3 / 3 / -0.19 | 4 / 2 / -1.16 | 2 / 1 / -1.35 | 29% | 57% | 14% | 0.58 | 3.7 |
| ABBV | 5 / 2 / +0.51 | 1 / 1 / -1.31 | 2 / 2 / -1.45 | 5 / 3 / +0.17 | 25% | 75% | 0% | 0.68 | 4.4 |
| WMT | 4 / 3 / -1.07 | 7 / 7 / -0.10 | 7 / 5 / -0.47 | 1 / 0 / - | 47% | 53% | 0% | 0.62 | 7.3 |
| COST | 2 / 1 / +1.29 | 2 / 2 / -2.14 | 3 / 3 / -2.35 | 4 / 4 / -3.59 | 10% | 90% | 0% | 0.05 | 25.7 |
| KO | 3 / 1 / +1.19 | 4 / 4 / -1.05 | 4 / 2 / -5.57 | 2 / 1 / -1.33 | 25% | 75% | 0% | 0.08 | 16.7 |
| PEP | 3 / 1 / +1.79 | 2 / 2 / -1.42 | 3 / 3 / -1.97 | 2 / 0 / - | 33% | 50% | 17% | 0.35 | 8.6 |
| MCD | 5 / 4 / -0.68 | 2 / 0 / - | 4 / 1 / +0.75 | 2 / 1 / -1.59 | 33% | 67% | 0% | 0.45 | 4.2 |
| NKE | 1 / 0 / - | 2 / 1 / +1.83 | 6 / 3 / +0.63 | 0 / 0 / - | 75% | 25% | 0% | 4.14 | 1.2 |
| HD | 4 / 3 / -0.51 | 4 / 4 / -5.26 | 3 / 1 / -1.39 | 4 / 3 / -2.86 | 18% | 82% | 0% | 0.10 | 32.5 |
| DIS | 3 / 3 / +2.31 | 3 / 2 / -0.07 | 3 / 2 / +0.12 | 4 / 4 / -0.76 | 55% | 45% | 0% | 1.55 | 3.2 |
| TSLA | 6 / 4 / -1.40 | 3 / 1 / -2.71 | 7 / 3 / -0.49 | 4 / 2 / +0.03 | 20% | 80% | 0% | 0.26 | 9.8 |
| XOM | 4 / 3 / -0.39 | 2 / 1 / -1.94 | 4 / 2 / -1.43 | 3 / 3 / +0.52 | 33% | 67% | 0% | 0.56 | 6.5 |
| CVX | 4 / 3 / +0.57 | 2 / 2 / -1.67 | 4 / 4 / +0.06 | 3 / 1 / -2.36 | 30% | 70% | 0% | 0.67 | 11.4 |
| CAT | 3 / 0 / - | 1 / 0 / - | 7 / 5 / -0.07 | 1 / 0 / - | 40% | 60% | 0% | 0.93 | 3.4 |
| BA | 2 / 0 / - | 3 / 2 / -1.32 | 5 / 4 / -0.04 | 1 / 1 / -2.76 | 14% | 86% | 0% | 0.43 | 8.5 |
| LMT | 2 / 2 / -1.51 | 2 / 1 / +1.40 | 8 / 4 / -0.95 | 4 / 4 / -0.86 | 27% | 73% | 0% | 0.33 | 11.2 |
| UPS | 1 / 1 / +1.57 | 5 / 4 / -0.53 | 2 / 1 / -1.16 | 3 / 2 / -1.53 | 25% | 75% | 0% | 0.42 | 7.1 |
| VZ | 2 / 1 / +1.78 | 2 / 1 / +3.87 | 2 / 2 / -1.83 | 5 / 3 / +1.46 | 71% | 29% | 0% | 2.74 | 3.7 |
| NEE | 4 / 3 / +0.47 | 4 / 3 / -1.09 | 4 / 3 / +1.15 | 1 / 1 / +0.84 | 70% | 30% | 0% | 1.40 | 3.3 |

### Veredicto: 5 minutos, variante pre-registrada (MSS sobre fractal de 2 velas)

- Largos: fuera de muestra 81 trades, expectancy -0.871 R (+-0.293), en muestra -0.757 R. NO supera a la linea base al azar (azar -0.459 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- Cortos (solo backtest): fuera de muestra 71 trades, expectancy -0.794 R (+-0.254), en muestra -0.678 R. NO supera a la linea base al azar (azar -0.460 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.

## Velas de 15 minutos, regla literal (MSS sobre swing N=5)

En muestra: 2026-09-18 a 2026-10-31. Fuera de muestra: 2026-11-01 a 2026-12-01. Barras descartadas por datos faltantes o malos: 0.
Velas de 15 minutos de Yahoo (60d), solo la sesion regular (9:30 a 16:00 de Nueva York). Las primeras 200 velas son calentamiento (EMA200) y el resto se parte 3:2 en el tiempo. Mismas reglas y parametros que en diario: las expiraciones (10 velas) son de 15 minutos; el time stop sigue siendo 7 dias habiles. Precios ajustados por dividendos con el factor diario de cada fecha.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 3 | 33% | 2 (67%) (!) | 50% | 50% | 0% | +0.003 | 1.923 | 1.00 | 1.9 | +1.742 |
| LARGOS fuera de muestra | 2 | 50% | 1 (50%) (!) | 0% | 100% | 0% | -1.084 | - | 0.00 | 1.1 | -0.113 |
| CORTOS (solo backtest) en muestra | 4 | 50% | 2 (50%) (!) | 0% | 100% | 0% | -1.078 | 0.015 | 0.00 | 2.2 | +0.397 |
| CORTOS (solo backtest) fuera de muestra | 2 | 100% | 0 (0%) (!) | - | - | - | - | - | - | 0.0 | - |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 950 barridos -> 618 cancelados (cierre de vuelta mas alla del nivel) y 323 expirados sin MSS -> 5 MSS -> 5 setups contados. Riesgo mediano: 5.5 ATR, asi que 2R pide un movimiento de unas 10.9 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 975 barridos -> 624 cancelados (cierre de vuelta mas alla del nivel) y 340 expirados sin MSS -> 6 MSS -> 6 setups contados. Riesgo mediano: 3.0 ATR, asi que 2R pide un movimiento de unas 6.0 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 0 | 0 | 1 |
| Largos OOS | 0 | 0 | 1 |
| Cortos IS | 0 | 0 | 2 |
| Cortos OOS | 0 | 0 | 2 |

De los invalidados por objetivo, 0 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | +0.003 | +1.742 | -0.117 | -2.051 a +2.258 | 54% |
| Largos OOS | -1.084 | -0.113 | +0.160 | -1.129 a +1.923 | 62% |
| Cortos IS | -1.078 | +0.397 | -0.415 | -1.396 a +0.540 | 57% |
| short OOS | - | - | - | - | - |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 1 | 1 (!) | 0% | -1.920 | 0.00 |
| Largos | IS | 40-60 | 1 | 1 (!) | 100% | +1.926 | inf |
| Largos | IS | 60-80 | 0 | 0 (!) | - | - | - |
| Largos | IS | 80-100 | 1 | 0 (!) | - | - | - |
| Largos | OOS | 0-40 | 0 | 0 (!) | - | - | - |
| Largos | OOS | 40-60 | 0 | 0 (!) | - | - | - |
| Largos | OOS | 60-80 | 1 | 1 (!) | 0% | -1.084 | 0.00 |
| Largos | OOS | 80-100 | 1 | 0 (!) | - | - | - |
| Cortos | IS | 0-40 | 0 | 0 (!) | - | - | - |
| Cortos | IS | 40-60 | 0 | 0 (!) | - | - | - |
| Cortos | IS | 60-80 | 3 | 1 (!) | 0% | -1.063 | 0.00 |
| Cortos | IS | 80-100 | 1 | 1 (!) | 0% | -1.093 | 0.00 |
| Cortos | OOS | 0-40 | 0 | 0 (!) | - | - | - |
| Cortos | OOS | 40-60 | 1 | 0 (!) | - | - | - |
| Cortos | OOS | 60-80 | 1 | 0 (!) | - | - | - |
| Cortos | OOS | 80-100 | 0 | 0 (!) | - | - | - |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 2 | 1 | +1.926 |
| Largos | IS | 50% del tramo | 1 | 1 | -1.920 |
| Largos | OOS | FVG | 2 | 1 | -1.084 |
| Largos | OOS | 50% del tramo | 0 | 0 | - |
| Cortos | IS | FVG | 2 | 2 | -1.078 |
| Cortos | IS | 50% del tramo | 2 | 0 | - |
| Cortos | OOS | FVG | 0 | 0 | - |
| Cortos | OOS | 50% del tramo | 2 | 0 | - |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | +0.257 | -1.000 |
| 0.1% | +0.003 | -1.084 |
| 0.2% | -0.251 | -1.168 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | - | - | - | - | 0.0 |
| MSFT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NVDA | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| GOOGL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| AMZN | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| META | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| AMD | 1 / 1 / +1.93 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| ORCL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CRM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ADBE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| INTC | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NFLX | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| JPM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BAC | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| GS | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| V | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| JNJ | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| UNH | 1 / 1 / -1.92 | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0% | 100% | 0% | 0.00 | 1.9 |
| PFE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| LLY | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.09 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| MRK | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ABBV | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| WMT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| COST | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| KO | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| PEP | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MCD | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NKE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| HD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| DIS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| TSLA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| XOM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CVX | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CAT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BA | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.06 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| LMT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| UPS | 0 / 0 / - | 1 / 1 / -1.08 | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| VZ | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NEE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |

### Veredicto: 15 minutos, regla literal (MSS sobre swing N=5)

- Largos: fuera de muestra 1 trades, expectancy -1.084 R (+--), en muestra +0.003 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar +0.160 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- Cortos (solo backtest): sin trades fuera de muestra.

## Velas de 15 minutos, variante pre-registrada (MSS sobre fractal de 2 velas)

En muestra: 2026-09-18 a 2026-10-31. Fuera de muestra: 2026-11-01 a 2026-12-01. Barras descartadas por datos faltantes o malos: 0.
Velas de 15 minutos de Yahoo (60d), solo la sesion regular (9:30 a 16:00 de Nueva York). Las primeras 200 velas son calentamiento (EMA200) y el resto se parte 3:2 en el tiempo. Mismas reglas y parametros que en diario: las expiraciones (10 velas) son de 15 minutos; el time stop sigue siendo 7 dias habiles. Precios ajustados por dividendos con el factor diario de cada fecha.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 48 | 38% | 30 (62%) | 47% | 53% | 0% | +0.161 | 0.294 | 1.23 | 8.4 | -0.162 |
| LARGOS fuera de muestra | 27 | 44% | 15 (56%) (!) | 20% | 53% | 27% | -0.392 | 0.372 | 0.53 | 8.1 | +0.137 |
| CORTOS (solo backtest) en muestra | 45 | 42% | 26 (58%) (!) | 27% | 69% | 4% | -0.122 | 0.520 | 0.88 | 10.2 | +0.389 |
| CORTOS (solo backtest) fuera de muestra | 27 | 41% | 16 (59%) (!) | 25% | 69% | 6% | -0.531 | 0.368 | 0.45 | 9.7 | -0.542 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 907 barridos -> 587 cancelados (cierre de vuelta mas alla del nivel) y 241 expirados sin MSS -> 75 MSS -> 75 setups contados. Riesgo mediano: 2.9 ATR, asi que 2R pide un movimiento de unas 5.9 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 912 barridos -> 575 cancelados (cierre de vuelta mas alla del nivel) y 261 expirados sin MSS -> 71 MSS -> 72 setups contados. Riesgo mediano: 2.6 ATR, asi que 2R pide un movimiento de unas 5.1 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 1 | 0 | 17 |
| Largos OOS | 1 | 0 | 11 |
| Cortos IS | 4 | 0 | 15 |
| Cortos OOS | 2 | 1 | 8 |

De los invalidados por objetivo, 0 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | +0.161 | -0.162 | -0.075 | -0.604 a +0.475 | 24% |
| Largos OOS | -0.392 | +0.137 | -0.075 | -0.727 a +0.602 | 78% |
| Cortos IS | -0.122 | +0.389 | -0.310 | -0.829 a +0.288 | 26% |
| Cortos OOS | -0.531 | -0.542 | -0.163 | -0.801 a +0.558 | 81% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 11 | 9 (!) | 44% | +0.073 | 1.10 |
| Largos | IS | 40-60 | 18 | 10 (!) | 50% | +0.239 | 1.36 |
| Largos | IS | 60-80 | 16 | 10 (!) | 50% | +0.291 | 1.47 |
| Largos | IS | 80-100 | 3 | 1 (!) | 0% | -1.112 | 0.00 |
| Largos | OOS | 0-40 | 6 | 3 (!) | 33% | -0.248 | 0.72 |
| Largos | OOS | 40-60 | 9 | 5 (!) | 20% | -0.940 | 0.26 |
| Largos | OOS | 60-80 | 11 | 7 (!) | 14% | -0.063 | 0.87 |
| Largos | OOS | 80-100 | 1 | 0 (!) | - | - | - |
| Cortos | IS | 0-40 | 7 | 4 (!) | 50% | +2.559 | 5.52 |
| Cortos | IS | 40-60 | 19 | 11 (!) | 9% | -1.208 | 0.11 |
| Cortos | IS | 60-80 | 16 | 8 (!) | 38% | +0.099 | 1.14 |
| Cortos | IS | 80-100 | 3 | 3 (!) | 33% | -0.304 | 0.65 |
| Cortos | OOS | 0-40 | 6 | 4 (!) | 25% | -0.520 | 0.48 |
| Cortos | OOS | 40-60 | 11 | 4 (!) | 50% | +0.371 | 1.67 |
| Cortos | OOS | 60-80 | 9 | 7 (!) | 14% | -0.980 | 0.17 |
| Cortos | OOS | 80-100 | 1 | 1 (!) | 0% | -1.042 | 0.00 |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 28 | 20 | +0.250 |
| Largos | IS | 50% del tramo | 20 | 10 | -0.015 |
| Largos | OOS | FVG | 15 | 11 | -0.171 |
| Largos | OOS | 50% del tramo | 12 | 4 | -1.001 |
| Cortos | IS | FVG | 22 | 20 | -0.430 |
| Cortos | IS | 50% del tramo | 23 | 6 | +0.904 |
| Cortos | OOS | FVG | 10 | 8 | -0.909 |
| Cortos | OOS | 50% del tramo | 17 | 8 | -0.154 |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | +0.374 | -0.191 |
| 0.1% | +0.161 | -0.392 |
| 0.2% | -0.052 | -0.593 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 1 / 1 / -1.20 | 1 / 1 / -0.06 | 1 / 0 / - | 2 / 0 / - | 0% | 50% | 50% | 0.00 | 1.3 |
| MSFT | 0 / 0 / - | 1 / 0 / - | 2 / 1 / -1.14 | 1 / 1 / +1.83 | 50% | 50% | 0% | 1.60 | 1.1 |
| NVDA | 0 / 0 / - | 1 / 0 / - | 1 / 0 / - | 1 / 0 / - | - | - | - | - | 0.0 |
| GOOGL | 0 / 0 / - | 1 / 1 / +1.93 | 3 / 1 / -1.09 | 0 / 0 / - | 50% | 50% | 0% | 1.77 | 1.1 |
| AMZN | 3 / 3 / +0.43 | 1 / 1 / -1.49 | 0 / 0 / - | 1 / 0 / - | 50% | 50% | 0% | 0.95 | 3.7 |
| META | 3 / 2 / +0.30 | 0 / 0 / - | 2 / 2 / +0.35 | 0 / 0 / - | 50% | 50% | 0% | 1.56 | 2.3 |
| AMD | 1 / 1 / +1.93 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| ORCL | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CRM | 1 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ADBE | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | 1 / 0 / - | - | - | - | - | 0.0 |
| INTC | 3 / 1 / -0.58 | 0 / 0 / - | 5 / 2 / -1.12 | 1 / 1 / +1.93 | 25% | 75% | 0% | 0.68 | 2.8 |
| NFLX | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +10.61 | 1 / 1 / -1.11 | 50% | 50% | 0% | 9.51 | 1.1 |
| JPM | 0 / 0 / - | 1 / 0 / - | 2 / 2 / +1.75 | 1 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| BAC | 2 / 1 / +1.71 | 1 / 1 / -1.05 | 1 / 0 / - | 0 / 0 / - | 50% | 50% | 0% | 1.64 | 1.0 |
| GS | 1 / 1 / -1.32 | 0 / 0 / - | 3 / 1 / +1.89 | 1 / 1 / -1.67 | 33% | 67% | 0% | 0.63 | 1.7 |
| V | 0 / 0 / - | 1 / 1 / -1.17 | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.2 |
| MA | 3 / 2 / -1.31 | 1 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0% | 100% | 0% | 0.00 | 2.6 |
| JNJ | 1 / 1 / -1.15 | 0 / 0 / - | 1 / 1 / -1.53 | 1 / 0 / - | 0% | 100% | 0% | 0.00 | 2.7 |
| UNH | 1 / 1 / -1.92 | 2 / 0 / - | 1 / 1 / +1.22 | 2 / 1 / -1.35 | 0% | 67% | 33% | 0.37 | 3.3 |
| PFE | 1 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| LLY | 1 / 1 / +1.87 | 0 / 0 / - | 2 / 1 / -1.09 | 0 / 0 / - | 50% | 50% | 0% | 1.71 | 1.1 |
| MRK | 2 / 1 / +2.03 | 1 / 1 / -0.98 | 0 / 0 / - | 0 / 0 / - | 50% | 0% | 50% | 2.07 | 1.0 |
| ABBV | 2 / 1 / +1.67 | 0 / 0 / - | 0 / 0 / - | 4 / 3 / -0.21 | 50% | 50% | 0% | 1.41 | 1.3 |
| WMT | 2 / 1 / +1.81 | 2 / 2 / -2.03 | 0 / 0 / - | 1 / 1 / -1.11 | 25% | 75% | 0% | 0.35 | 5.2 |
| COST | 1 / 1 / -1.11 | 2 / 2 / -0.62 | 0 / 0 / - | 0 / 0 / - | 0% | 67% | 33% | 0.03 | 2.4 |
| KO | 2 / 1 / +1.86 | 0 / 0 / - | 2 / 2 / +0.30 | 0 / 0 / - | 67% | 33% | 0% | 3.22 | 1.1 |
| PEP | 1 / 1 / +1.84 | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| MCD | 2 / 0 / - | 1 / 0 / - | 2 / 2 / -1.75 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 3.5 |
| NKE | 1 / 1 / -1.13 | 1 / 1 / -1.14 | 2 / 1 / -1.09 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 3.4 |
| HD | 2 / 0 / - | 2 / 1 / +2.11 | 1 / 1 / -2.53 | 0 / 0 / - | 50% | 50% | 0% | 0.84 | 2.5 |
| DIS | 0 / 0 / - | 1 / 0 / - | 2 / 2 / -1.22 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 2.4 |
| TSLA | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.27 | 1 / 1 / -1.04 | 0% | 100% | 0% | 0.00 | 2.3 |
| XOM | 3 / 2 / +0.36 | 1 / 0 / - | 2 / 1 / -3.30 | 2 / 2 / -0.70 | 40% | 60% | 0% | 0.46 | 6.1 |
| CVX | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CAT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.04 | 0% | 100% | 0% | 0.00 | 1.0 |
| BA | 3 / 2 / +0.34 | 0 / 0 / - | 2 / 1 / -1.06 | 0 / 0 / - | 33% | 67% | 0% | 0.83 | 2.3 |
| LMT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.29 | 0% | 100% | 0% | 0.00 | 1.3 |
| UPS | 2 / 2 / +0.34 | 1 / 1 / +0.75 | 1 / 1 / -1.10 | 0 / 0 / - | 25% | 50% | 25% | 1.15 | 1.2 |
| VZ | 2 / 1 / -1.30 | 0 / 0 / - | 0 / 0 / - | 3 / 2 / -0.80 | 0% | 67% | 33% | 0.00 | 2.9 |
| NEE | 1 / 1 / -1.53 | 2 / 2 / +0.25 | 1 / 1 / +1.71 | 0 / 0 / - | 50% | 50% | 0% | 1.25 | 1.5 |

### Veredicto: 15 minutos, variante pre-registrada (MSS sobre fractal de 2 velas)

- Largos: fuera de muestra 15 trades, expectancy -0.392 R (+-0.372), en muestra +0.161 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.075 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- Cortos (solo backtest): fuera de muestra 16 trades, expectancy -0.531 R (+-0.368), en muestra -0.122 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.163 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.

## Velas de 30 minutos, regla literal (MSS sobre swing N=5)

En muestra: 2026-09-30 a 2026-11-05. Fuera de muestra: 2026-11-06 a 2026-12-01. Barras descartadas por datos faltantes o malos: 0.
Velas de 30 minutos de Yahoo (60d), solo la sesion regular (9:30 a 16:00 de Nueva York). Las primeras 200 velas son calentamiento (EMA200) y el resto se parte 3:2 en el tiempo. Mismas reglas y parametros que en diario: las expiraciones (10 velas) son de 30 minutos; el time stop sigue siendo 7 dias habiles. Precios ajustados por dividendos con el factor diario de cada fecha.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 1 | 0% | 1 (100%) (!) | 0% | 100% | 0% | -1.087 | - | 0.00 | 1.1 | +1.927 |
| LARGOS fuera de muestra | 0 | - | 0 (-) (!) | - | - | - | - | - | - | 0.0 | - |
| CORTOS (solo backtest) en muestra | 3 | 33% | 2 (67%) (!) | 50% | 0% | 50% | +0.960 | 0.948 | inf | 0.0 | -1.168 |
| CORTOS (solo backtest) fuera de muestra | 3 | 0% | 3 (100%) (!) | 67% | 33% | 0% | +0.957 | 1.127 | 3.22 | 1.3 | +0.515 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 441 barridos -> 280 cancelados (cierre de vuelta mas alla del nivel) y 157 expirados sin MSS -> 1 MSS -> 1 setups contados. Riesgo mediano: 3.6 ATR, asi que 2R pide un movimiento de unas 7.2 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 436 barridos -> 262 cancelados (cierre de vuelta mas alla del nivel) y 165 expirados sin MSS -> 7 MSS -> 6 setups contados. Riesgo mediano: 4.4 ATR, asi que 2R pide un movimiento de unas 8.8 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 0 | 0 | 0 |
| Largos OOS | 0 | 0 | 0 |
| Cortos IS | 0 | 0 | 1 |
| Cortos OOS | 0 | 0 | 0 |

De los invalidados por objetivo, 0 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | -1.087 | +1.927 | +0.570 | -3.822 a +1.932 | 81% |
| long OOS | - | - | - | - | - |
| Cortos IS | +0.960 | -1.168 | -0.435 | -1.281 a +0.999 | 5% |
| Cortos OOS | +0.957 | +0.515 | +0.107 | -1.137 a +1.350 | 12% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 0 | 0 (!) | - | - | - |
| Largos | IS | 40-60 | 1 | 1 (!) | 0% | -1.087 | 0.00 |
| Largos | IS | 60-80 | 0 | 0 (!) | - | - | - |
| Largos | IS | 80-100 | 0 | 0 (!) | - | - | - |
| Largos | OOS | 0-40 | 0 | 0 (!) | - | - | - |
| Largos | OOS | 40-60 | 0 | 0 (!) | - | - | - |
| Largos | OOS | 60-80 | 0 | 0 (!) | - | - | - |
| Largos | OOS | 80-100 | 0 | 0 (!) | - | - | - |
| Cortos | IS | 0-40 | 1 | 0 (!) | - | - | - |
| Cortos | IS | 40-60 | 1 | 1 (!) | 100% | +1.908 | inf |
| Cortos | IS | 60-80 | 1 | 1 (!) | 0% | +0.012 | inf |
| Cortos | IS | 80-100 | 0 | 0 (!) | - | - | - |
| Cortos | OOS | 0-40 | 1 | 1 (!) | 0% | -1.291 | 0.00 |
| Cortos | OOS | 40-60 | 1 | 1 (!) | 100% | +2.233 | inf |
| Cortos | OOS | 60-80 | 1 | 1 (!) | 100% | +1.928 | inf |
| Cortos | OOS | 80-100 | 0 | 0 (!) | - | - | - |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 1 | 1 | -1.087 |
| Largos | IS | 50% del tramo | 0 | 0 | - |
| Largos | OOS | FVG | 0 | 0 | - |
| Largos | OOS | 50% del tramo | 0 | 0 | - |
| Cortos | IS | FVG | 2 | 2 | +0.960 |
| Cortos | IS | 50% del tramo | 1 | 0 | - |
| Cortos | OOS | FVG | 1 | 1 | +1.928 |
| Cortos | OOS | 50% del tramo | 2 | 2 | +0.471 |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | -1.000 | - |
| 0.1% | -1.087 | - |
| 0.2% | -1.175 | - |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MSFT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NVDA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +2.23 | 100% | 0% | 0% | inf | 0.0 |
| GOOGL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| AMZN | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| META | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| AMD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ORCL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CRM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ADBE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| INTC | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NFLX | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| JPM | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BAC | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| GS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| V | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| JNJ | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| UNH | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +1.91 | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| PFE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +1.93 | 100% | 0% | 0% | inf | 0.0 |
| LLY | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MRK | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +0.01 | 0 / 0 / - | 0% | 0% | 100% | inf | 0.0 |
| ABBV | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| WMT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| COST | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| KO | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| PEP | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MCD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NKE | 1 / 1 / -1.09 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| HD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| DIS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.29 | 0% | 100% | 0% | 0.00 | 1.3 |
| TSLA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| XOM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CVX | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CAT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| LMT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| UPS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| VZ | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| NEE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |

### Veredicto: 30 minutos, regla literal (MSS sobre swing N=5)

- Largos: sin trades fuera de muestra.
- Cortos (solo backtest): fuera de muestra 3 trades, expectancy +0.957 R (+-1.127), en muestra +0.960 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. Supera al azar en promedio (+0.107 R) pero 12% de los sorteos al azar lo igualan o superan: la diferencia no es estadisticamente distinguible del azar.

## Velas de 30 minutos, variante pre-registrada (MSS sobre fractal de 2 velas)

En muestra: 2026-09-30 a 2026-11-05. Fuera de muestra: 2026-11-06 a 2026-12-01. Barras descartadas por datos faltantes o malos: 0.
Velas de 30 minutos de Yahoo (60d), solo la sesion regular (9:30 a 16:00 de Nueva York). Las primeras 200 velas son calentamiento (EMA200) y el resto se parte 3:2 en el tiempo. Mismas reglas y parametros que en diario: las expiraciones (10 velas) son de 30 minutos; el time stop sigue siendo 7 dias habiles. Precios ajustados por dividendos con el factor diario de cada fecha.

### Totales

Largos = lo unico operable en Fintual. Cortos solo en el backtest, aparte. (!) = menos de 30 trades: no concluyente. Expectancy y PF netos de costos. Base azar = misma cantidad de entradas en dias aleatorios, mismo stop en ATR y objetivo 2R, mismas salidas y costos.

| Grupo | Setups | Invalid. | Llenados | Llegan 2R | Stop | Tiempo | Expect. R | +-1 EE | PF | Max DD R | Base azar R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LARGOS en muestra | 20 | 35% | 13 (65%) (!) | 54% | 46% | 0% | +0.569 | 0.408 | 2.29 | 2.7 | +0.388 |
| LARGOS fuera de muestra | 10 | 40% | 6 (60%) (!) | 0% | 83% | 17% | -0.726 | 0.429 | 0.25 | 5.8 | +0.277 |
| CORTOS (solo backtest) en muestra | 22 | 32% | 15 (68%) (!) | 7% | 80% | 13% | -0.887 | 0.258 | 0.14 | 13.6 | -0.082 |
| CORTOS (solo backtest) fuera de muestra | 15 | 20% | 12 (80%) (!) | 50% | 33% | 17% | +0.908 | 0.534 | 3.16 | 2.9 | -0.591 |

Embudo largos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 417 barridos -> 262 cancelados (cierre de vuelta mas alla del nivel) y 122 expirados sin MSS -> 30 MSS -> 30 setups contados. Riesgo mediano: 2.9 ATR, asi que 2R pide un movimiento de unas 5.7 ATR antes del time stop.

Embudo cortos (barridos desde el inicio del periodo; setups contados por fecha de la orden): 414 barridos -> 247 cancelados (cierre de vuelta mas alla del nivel) y 127 expirados sin MSS -> 38 MSS -> 37 setups contados. Riesgo mediano: 2.8 ATR, asi que 2R pide un movimiento de unas 5.7 ATR antes del time stop.

Invalidaciones (setups no llenados), por motivo:

| Grupo | Objetivo antes de la entrada | Stop antes de llenarse | Sin llenarse en 10 velas |
|---|---|---|---|
| Largos IS | 3 | 1 | 3 |
| Largos OOS | 2 | 1 | 1 |
| Cortos IS | 2 | 1 | 4 |
| Cortos OOS | 1 | 0 | 2 |

De los invalidados por objetivo, 0 tocaron entrada y objetivo en la misma vela (orden interno desconocido: se cuentan como invalidados, no como ganadores).

### Linea base al azar (1000 sorteos adicionales con la misma semilla inicial)

| Grupo | Estrategia R | Azar (1er sorteo) R | Azar promedio R | Azar p5 a p95 | Sorteos >= estrategia |
|---|---|---|---|---|---|
| Largos IS | +0.569 | +0.388 | +0.282 | -0.423 a +0.957 | 23% |
| Largos OOS | -0.726 | +0.277 | -0.320 | -1.244 a +0.726 | 73% |
| Cortos IS | -0.887 | -0.082 | -0.328 | -0.827 a +0.206 | 97% |
| Cortos OOS | +0.908 | -0.591 | -0.020 | -0.713 a +0.738 | 1% |

### Por rango de calidad Q (largos y cortos por separado)

| Lado | Periodo | Q | Setups | Llenados | Llegan 2R | Expect. R | PF |
|---|---|---|---|---|---|---|---|
| Largos | IS | 0-40 | 3 | 3 (!) | 100% | +1.889 | inf |
| Largos | IS | 40-60 | 9 | 6 (!) | 50% | +0.472 | 2.04 |
| Largos | IS | 60-80 | 7 | 3 (!) | 33% | -0.020 | 0.97 |
| Largos | IS | 80-100 | 1 | 1 (!) | 0% | -1.044 | 0.00 |
| Largos | OOS | 0-40 | 4 | 1 (!) | 0% | -1.156 | 0.00 |
| Largos | OOS | 40-60 | 3 | 2 (!) | 0% | -1.169 | 0.00 |
| Largos | OOS | 60-80 | 3 | 3 (!) | 0% | -0.287 | 0.62 |
| Largos | OOS | 80-100 | 0 | 0 (!) | - | - | - |
| Cortos | IS | 0-40 | 5 | 3 (!) | 0% | -1.351 | 0.00 |
| Cortos | IS | 40-60 | 12 | 8 (!) | 12% | -0.766 | 0.26 |
| Cortos | IS | 60-80 | 5 | 4 (!) | 0% | -0.780 | 0.00 |
| Cortos | IS | 80-100 | 0 | 0 (!) | - | - | - |
| Cortos | OOS | 0-40 | 2 | 2 (!) | 50% | +1.316 | 3.04 |
| Cortos | OOS | 40-60 | 11 | 8 (!) | 50% | +0.817 | 2.83 |
| Cortos | OOS | 60-80 | 2 | 2 (!) | 50% | +0.862 | 10.34 |
| Cortos | OOS | 80-100 | 0 | 0 (!) | - | - | - |

### Por tipo de entrada

| Lado | Periodo | Entrada | Setups | Llenados | Expect. R |
|---|---|---|---|---|---|
| Largos | IS | FVG | 14 | 10 | +0.455 |
| Largos | IS | 50% del tramo | 6 | 3 | +0.949 |
| Largos | OOS | FVG | 4 | 4 | -0.516 |
| Largos | OOS | 50% del tramo | 6 | 2 | -1.144 |
| Cortos | IS | FVG | 12 | 11 | -0.650 |
| Cortos | IS | 50% del tramo | 10 | 4 | -1.538 |
| Cortos | OOS | FVG | 10 | 8 | +1.014 |
| Cortos | OOS | 50% del tramo | 5 | 4 | +0.695 |

### Sensibilidad a costos (largos, expectancy R)

| Costo por lado | En muestra | Fuera de muestra |
|---|---|---|
| 0.0% | +0.697 | -0.522 |
| 0.1% | +0.569 | -0.726 |
| 0.2% | +0.441 | -0.930 |

### Por simbolo

Setups / llenados / expectancy R neta. Con tan pocos trades por simbolo, ninguna fila es concluyente por si sola.

| Simbolo | Largos IS | Largos OOS | Cortos IS | Cortos OOS | Llegan 2R (todos) | Stop | Tiempo | PF todos | Max DD R |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 1 / 0 / - | 0 / 0 / - | 1 / 1 / -1.13 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| MSFT | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +1.91 | 100% | 0% | 0% | inf | 0.0 |
| NVDA | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 1 / 1 / +2.23 | 100% | 0% | 0% | inf | 0.0 |
| GOOGL | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| AMZN | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| META | 2 / 2 / -1.01 | 0 / 0 / - | 1 / 1 / -1.18 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 3.2 |
| AMD | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| ORCL | 2 / 2 / +0.42 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 50% | 50% | 0% | 1.81 | 1.0 |
| CRM | 1 / 0 / - | 0 / 0 / - | 1 / 1 / -1.05 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| ADBE | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| INTC | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.03 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.0 |
| NFLX | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| JPM | 0 / 0 / - | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BAC | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +0.27 | 0 / 0 / - | 0% | 0% | 100% | inf | 0.0 |
| GS | 0 / 0 / - | 0 / 0 / - | 2 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| V | 1 / 1 / +1.83 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| MA | 1 / 1 / +1.87 | 2 / 1 / -1.22 | 0 / 0 / - | 2 / 1 / -1.12 | 33% | 67% | 0% | 0.80 | 2.3 |
| JNJ | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +1.92 | 100% | 0% | 0% | inf | 0.0 |
| UNH | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +1.91 | 1 / 1 / -0.18 | 50% | 0% | 50% | 10.33 | 0.2 |
| PFE | 2 / 2 / +0.47 | 1 / 1 / -1.16 | 0 / 0 / - | 0 / 0 / - | 33% | 67% | 0% | 0.89 | 1.2 |
| LLY | 0 / 0 / - | 0 / 0 / - | 3 / 2 / -1.09 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 2.2 |
| MRK | 0 / 0 / - | 0 / 0 / - | 1 / 1 / +0.01 | 1 / 0 / - | 0% | 0% | 100% | inf | 0.0 |
| ABBV | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.14 | 2 / 2 / -0.01 | 0% | 67% | 33% | 0.50 | 2.3 |
| WMT | 1 / 0 / - | 0 / 0 / - | 1 / 1 / -1.28 | 1 / 1 / +1.67 | 50% | 50% | 0% | 1.30 | 1.3 |
| COST | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| KO | 1 / 1 / +1.87 | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | 100% | 0% | 0% | inf | 0.0 |
| PEP | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| MCD | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.62 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.6 |
| NKE | 1 / 1 / -1.09 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| HD | 3 / 1 / +1.92 | 1 / 1 / -1.21 | 0 / 0 / - | 1 / 1 / +3.92 | 67% | 33% | 0% | 4.81 | 1.2 |
| DIS | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 1 / 1 / -1.29 | 0% | 100% | 0% | 0.00 | 1.3 |
| TSLA | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| XOM | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| CVX | 2 / 2 / +0.62 | 0 / 0 / - | 0 / 0 / - | 0 / 0 / - | 50% | 50% | 0% | 2.86 | 0.7 |
| CAT | 0 / 0 / - | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| BA | 1 / 0 / - | 0 / 0 / - | 1 / 1 / -1.05 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 1.1 |
| LMT | 1 / 0 / - | 1 / 0 / - | 0 / 0 / - | 0 / 0 / - | - | - | - | - | 0.0 |
| UPS | 0 / 0 / - | 1 / 1 / -1.07 | 2 / 1 / -1.25 | 0 / 0 / - | 0% | 100% | 0% | 0.00 | 2.3 |
| VZ | 0 / 0 / - | 0 / 0 / - | 2 / 1 / -2.57 | 2 / 2 / +0.92 | 33% | 67% | 0% | 0.81 | 3.8 |
| NEE | 0 / 0 / - | 2 / 2 / +0.15 | 0 / 0 / - | 1 / 0 / - | 0% | 50% | 50% | 1.27 | 1.1 |

### Veredicto: 30 minutos, variante pre-registrada (MSS sobre fractal de 2 velas)

- Largos: fuera de muestra 6 trades, expectancy -0.726 R (+-0.429), en muestra +0.569 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. NO supera a la linea base al azar (azar -0.320 R en promedio): la estrategia no muestra ventaja sobre entrar en dias aleatorios con el mismo stop y objetivo. Ademas la expectancy neta es negativa o nula: pierde dinero despues de costos.
- Cortos (solo backtest): fuera de muestra 12 trades, expectancy +0.908 R (+-0.534), en muestra -0.887 R. ADVERTENCIA: menos de 30 trades, el resultado no es concluyente. Supera al azar (-0.020 R; solo 1% de los sorteos lo igualan).

## Limitaciones

- Sesgo de supervivencia: las 40 acciones se eligieron hoy entre las grandes y liquidas; las que quebraron o salieron del indice no estan.
- Velas OHLC: dentro de una vela no se sabe el orden de los precios. Se resuelve siempre en contra de la estrategia (stop antes que objetivo; entrada y objetivo en la misma vela = invalidado).
- Precios ajustados de Yahoo (fuente gratuita, no oficial): un dividendo ajustado cambia levemente los niveles historicos respecto de lo que se veia ese dia.
- Llenado de limites: se supone lleno al tocar el precio; en la realidad un toque exacto puede no llenar (sesgo a favor de la estrategia).
- Un setup por simbolo a la vez y sin limite de capital entre simbolos: no es una simulacion de cartera.
- Q es una puntuacion propia y transparente, fijada antes de los resultados; no es la de ningun indicador comercial.
- Velas de 5, 15 y 30 minutos: solo 2026-09-11 a 2026-12-01 (los 60 dias que entrega Yahoo). Es un solo regimen de mercado de unas semanas: el fuera de muestra son ~24 dias de bolsa. Con las claves de Alpaca (workflow Investigacion, estudio sweep-acciones) el mismo codigo corre sobre 5 anos.
