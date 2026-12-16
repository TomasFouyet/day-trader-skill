# Caja de las 09:00: resultados de las tres hipótesis de contexto

Estudio `trader-analyst/orb_context.py`, rama `research/orb-context`. Datos SIP de Alpaca en 5 minutos, de QQQ, SPY, IWM y DIA, del 13-12-2016 al 11-12-2026. Costo de 0,01% por lado. Descubrimiento: primer 60% de las sesiones (13-12-2016 a 07-12-2022). Validación: último 40% (08-12-2022 a 11-12-2026). Últimos 12 meses: 12-12-2025 a 11-12-2026, solo descriptivos, y se solapan con la validación. Bootstrap de 5.000 réplicas. Solo estadísticas agregadas, R y porcentajes.

## 1. Resumen ejecutivo

**Veredicto: ninguna de las tres hipótesis es una mejora robusta. No recomiendo implementar ninguna en el bot.**

| Hipótesis | Clasificación | Motivo principal |
|---|---|---|
| H1. Cortos solo con SPY bajo su SMA200 | **SIN EVIDENCIA SUFICIENTE** | Los cortos que elimina pierden en ambos períodos, ambos modelos y los tres vecinos (vista pareada). Pero la simulación completa no lo confirma: −20,2R en descubrimiento con el modelo regular. p ajustado en validación entre 0,90 y 0,99. |
| H2. Trailing con margen de 0,5R | **DESCARTADA** | En la simulación completa empeora el total en ambos modelos (−36,6R y −36,5R). En la vista pareada el efecto es casi cero (+5,0R en 10 años, modelo regular). En cartera sube la caída de 11,2% a 14,2% sin ganar más. |
| H3. 2 de los otros 3 índices rompen a la baja antes | **DESCARTADA** | En la simulación completa empeora en todos los períodos y modelos (−84,5R en 10 años, modelo regular). En validación, la vista pareada del modelo regular también es negativa. |

El Reality Check de White sobre las 36 variantes da p 0,47 en descubrimiento y p 0,42 en validación (0,44 y 0,34 con bloques de 3 meses). Con las 12 variantes exploratorias, la familia sube a 48 contrastes y da p 0,48 y 0,44. Ninguna variante se separa del azar.

**Hallazgos más importantes que las hipótesis:**

1. **Cómo se simula la ejecución cambia el resultado de la estrategia más que cualquier filtro.**
   - La base pasa de +51,8R con el motor de siempre a +199,0R con el modelo regular, en 10 años.
   - Casi toda la diferencia viene de no ejecutar stops ni objetivos fuera del horario regular: +129R a +150R, con t de 2,1 a 2,5.
   - Las órdenes GTC del bot en Alpaca no se ejecutan fuera del horario regular, así que el modelo regular es el más parecido al bot real. Esto es una corrección del simulador, no una mejora de la estrategia.
2. **El stop que sigue a la caja anterior vuelve a salir peor que no usarlo.** Quitarlo (referencia fuera de la familia) mejora en descubrimiento y en validación, en ambos modelos:
   - modelo regular: +132R en 10 años, t 1,21;
   - motor: +134R en 10 años, t 1,42.
   - En cartera, rentabilidad +66,3% contra +42,6% y caída 7,5% contra 11,2%.
   - **El bot revisa ese stop en cada pasada, no una vez al día como el backtest, y eso empeora aún más el resultado.** En cartera da +33,8% contra +42,6%, con caída 14,7% contra 11,2%.
   - No es significativo, así que se clasifica como prometedor pero inconcluso. Pero la regla no está validada y es la que el bot tiene encendida.
3. **Los cortos pierden en todos los períodos y modelos.** En el modelo regular, los largos suman +288,3R y los cortos −89,3R en 10 años.

## 2. Auditoría de la implementación de ChatGPT

### Lo que está bien

- **Sin mirar el futuro en H1.** La SMA usa solo cierres regulares de sesiones anteriores. Un test lo comprueba.
- **Sin mirar el futuro en H3.** Solo cuentan rupturas de otros índices en una vela estrictamente anterior; ni simultáneas ni futuras. Un test lo comprueba.
- **Margen de H2.** El margen se suma al borde de la caja anterior en R inicial, y `walk` mantiene el breakeven y que el stop nunca retroceda.
- **Corte del período.** La división 60/40 corta las velas mismas: una operación no puede ver al otro lado del corte. Un test lo comprueba.
- **Meses sin operaciones.** Se incluyen en las series mensuales.
- **Dos vistas.** La pareada (mismas oportunidades que la base) y la completa (cada índice con su propia disponibilidad) están bien separadas.
- **El modelo regular:**
  - arma la caja con el premercado, pero sale solo en horario regular;
  - calcula el objetivo desde el cierre de la señal, como el bot;
  - acepta solo la apertura de la vela de las 13:00;
  - liquida el día 20 a las 15:30.
- **Configuración como el bot:** `min_box_bars` 3 y `block_after_loss` False. Velas OHLC sin `clean_spikes`.
- **Reality Check.** Incluye las 36 variantes. El p ajustado por máximo t con bloques circulares de 3 meses es una corrección válida para pruebas múltiples.
- **Criterios de aceptación.** Exigen el centro y los dos vecinos positivos en ambos tramos, vistas y modelos, robustez sin las 5 mejores operaciones y sin los 5 mejores días, al menos 3 ETF comunes y p ajustado < 0,05 en validación.

### Errores y omisiones corregidos

| # | Problema | Tipo | Corrección |
|---|---|---|---|
| 1 | En la simulación completa, un corto rechazado por H1 o H3 terminaba el día del índice. Así también se perdían los largos posteriores que la base sí toma, lo que contradice "mantener todas las entradas largas actuales". | Error de especificación | Se mantiene el resultado pre-registrado. Se agrega la vista exploratoria `libre-largos`: tras un corto rechazado solo se saltan los cortos de ese día. Se declaró después de ver los primeros resultados, así que la familia se amplía a 48 contrastes y los p ajustados usan los 48. |
| 2 | No modelaba cómo el bot mueve realmente el stop que sigue a la caja anterior: en cada pasada, con el último cierre, premercado incluido. | Omisión metodológica (punto 3 de la auditoría) | `walk(..., per_pass=True)`. Referencias `pasada` y `margen-x-pasada`, fuera de la familia. |
| 3 | No cuantificaba de dónde viene la diferencia entre el motor y el modelo regular. | Omisión | Descomposición: cada una de las 4 diferencias activada sola en el motor y desactivada sola en el regular. |
| 4 | Faltaban métricas: profit factor, Sharpe anualizado y duración. | Omisión | Agregadas. Sharpe mensual sin anualizar, ×√12, y diario ×√252 para comparar con estudios anteriores. |
| 5 | No había etapa de cartera ni curva marcada a mercado. | Omisión | `portfolio()` con las reglas de `orb_portfolio.py`, curva diaria marcada al cierre regular y comprar y mantener QQQ y SPY. |
| 6 | El Reality Check principal remuestrea meses sueltos. | Mejora | Se agrega el p por bloques de 3 meses junto al otro. |
| 7 | Sin el módulo de datos de mercado, `load()` fallaba con AttributeError. Además, los errores inesperados no mostraban la causa. | Robustez | Comprobación explícita y traceback (solo datos de mercado). |
| 8 | Error propio, detectado y corregido antes de usar los resultados: la descomposición de ejecución corría dos veces por índice. | Error de programación | Corregido, con un test. La corrida 49791381805 queda reemplazada. |

Tests nuevos:
- `walk` reproduce exactamente a `orb_shortexit.walk` en 400 recorridos aleatorios.
- El stop por pasada se mueve con un cierre de premercado.
- Reglas de dinero de la cartera.
- La vista exploratoria conserva el largo.
- Cada variante de ejecución corre una vez.

Toda la suite pasa: 718 tests.

### Simplificaciones que se mantienen (no son errores)

- **Orden dentro de la vela:** el stop se revisa antes que el objetivo, y un salto más allá de un nivel se llena en la apertura.
- **En la vela de llenado solo se revisa el stop.**
- **Lo que no se simula:**
  - el feed IEX;
  - la latencia y el margen de gracia de 10 minutos;
  - los llenados parciales y el redondeo de acciones;
  - el recorte por tamaño (`trim_oversized`), aproximado en cartera con el tope del 25% al entrar.
- **Las operaciones abiertas al final de cada tramo se liquidan ahí.**

## 3. Diferencias entre el bot y el simulador

| # | Diferencia | Estado en el estudio | Impacto medido (base, 10 años) |
|---|---|---|---|
| 1 | Objetivo del 70% calculado desde la señal (bot) o desde el llenado (motor) | Regular: desde la señal | Pequeño: −8,5R en el motor, −9,4R en el regular (t −0,7) |
| 2 | Salidas en horario extendido | Regular: solo horario regular. Las órdenes GTC de Alpaca no se ejecutan fuera de horario, así que el bot real se comporta así | **El principal:** +129,3R en el motor (t 2,14) y −150,2R en el regular (t −2,52). Los stops tocados en el premercado fino perjudican al motor |
| 3 | Stop que sigue a la caja: el bot lo revisa en cada pasada, el backtest una vez al día a las 09:55 | Referencia `pasada` | Regular −8,6R (t −0,21). Motor −35,1R. En cartera, +33,8% contra +42,6% y caída 14,7% contra 11,2% |
| 4 | `min_box_bars` 6 en otros estudios, 3 en el bot | Aquí 3, como el bot | No aislado. Es parte de la diferencia con la referencia histórica |
| 5 | `block_after_loss` True en `orb_shortexit.LIVE`, False en el bot | Aquí False, como el bot | No aislado. Es parte de la diferencia con la referencia histórica |
| 6 | Señal de las 12:55 que cierra a las 13:00 | Regular: solo la apertura de las 13:00 | Pequeño: +4,3R en el motor, −9,9R en el regular |
| 7 | Liquidación del día 20 desde las 15:30 | Regular: a las 15:30 | Prácticamente nulo: ±0,2R |
| 8 | `clean_spikes()` puede tocar una apertura con el cierre de la misma vela | Aquí no se aplica (OHLC crudo) | No aislado. En SIP no debería haber picos aislados |
| 9 | IEX en vivo, SIP en el histórico | No simulado: este estudio usa solo SIP | Desconocido. H3 depende de qué índice rompe primero, así que es la más sensible a esta diferencia |
| 10 | Premercado en la caja aunque las salidas sean solo en horario regular | Verificado: las cajas se arman con todas las velas antes de filtrar | Correcto |

**Diferencia con la referencia histórica** (corrida 48869667818: 4.218 operaciones, +102,5R):
- Con el motor, la base de este estudio da 4.226 operaciones y +51,8R.
- Cambian cuatro cosas: `min_box_bars` (6 → 3), `block_after_loss` (True → False), datos crudos sin `clean_spikes` y la liquidación en el corte 60/40.
- Las dos coinciden en lo esencial: la validación es cero (+1,4R antes, −0,1R ahora), los últimos 12 meses son negativos (−26,8R y −26,2R) y los cortos pierden.
- La corrección importante es otra: con el modelo regular, más realista, la base es +199,0R en 10 años y +39,1R en validación.

## 4 a 8. Resultados

Todas las métricas en R son de **cohortes por fecha de entrada**: el resultado completo de una operación cuenta en su día o mes de entrada. No son una curva diaria marcada a mercado; esa está en la sección 9. La caída máxima en R se mide sobre cohortes diarias. ΔR es la diferencia contra la base del mismo modelo. En la vista pareada, una entrada eliminada aporta 0R.

### Base por modelo y período

| Modelo | Período | N | Ganadoras | R/op | R total | Caída (R) | Sharpe mensual | Sharpe anual (mensual×√12) | Sharpe diario anualizado | Profit factor | Duración (sesiones) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| motor | desc | 2577 | 39,9% | +0,0201 | +51,9 | 64,1 | +0,072 | +0,25 | +0,22 | 1,031 | 1,8 |
| motor | valid | 1649 | 39,4% | -0,0001 | -0,1 | 59,6 | -0,000 | -0,00 | -0,00 | 1,000 | 1,9 |
| motor | 12m | 401 | 37,7% | -0,0653 | -26,2 | 53,7 | -0,248 | -0,86 | -0,80 | 0,901 | 2,1 |
| motor | todo | 4226 | 39,7% | +0,0122 | +51,8 | 64,1 | +0,041 | +0,14 | +0,14 | 1,019 | 1,8 |
| regular | desc | 2332 | 41,1% | +0,0686 | +159,9 | 66,8 | +0,208 | +0,72 | +0,67 | 1,103 | 2,1 |
| regular | valid | 1482 | 40,6% | +0,0264 | +39,1 | 64,6 | +0,062 | +0,21 | +0,26 | 1,039 | 2,2 |
| regular | 12m | 359 | 38,2% | -0,0686 | -24,6 | 56,7 | -0,253 | -0,88 | -0,71 | 0,904 | 2,4 |
| regular | todo | 3814 | 40,9% | +0,0522 | +199,0 | 66,8 | +0,142 | +0,49 | +0,51 | 1,078 | 2,2 |

### Las 36 variantes pre-registradas y las 12 exploratorias (ΔR contra su base)

| Modelo | Vista | Regla | ΔR desc | ΔR valid | ΔR 12m | ΔR todo | t valid | p ajustado valid | Sin 5 mejores ops (valid) | Sin 5 mejores días (valid) | ETF que mejoran (valid) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| motor | pares | sma-180 | +47,4 | +38,1 | -1,2 | +85,5 | +0,80 | 0,852 | +31,1 | +17,4 | DIA, IWM, QQQ, SPY |
| motor | pares | **sma-200** | +53,5 | +32,5 | -4,5 | +86,0 | +0,68 | 0,900 | +25,5 | +11,8 | DIA, IWM, QQQ, SPY |
| motor | pares | sma-220 | +57,6 | +38,9 | -1,6 | +96,5 | +0,77 | 0,866 | +31,9 | +18,1 | DIA, IWM, SPY |
| motor | pares | previos-1 | +11,3 | -22,1 | -19,7 | -10,7 | -0,77 | 1,000 | -28,0 | -35,6 | IWM |
| motor | pares | **previos-2** | +63,9 | +13,3 | -11,4 | +77,2 | +0,33 | 0,977 | +1,4 | -6,8 | IWM |
| motor | pares | previos-3 | +73,2 | +18,2 | -6,7 | +91,5 | +0,37 | 0,971 | +6,3 | -2,0 | IWM, SPY |
| motor | pares | margen-0.25 | +15,4 | +7,3 | +0,8 | +22,7 | +1,31 | 0,564 | -2,0 | -1,9 | IWM, SPY |
| motor | pares | **margen-0.5** | +3,1 | +12,2 | +1,3 | +15,3 | +1,08 | 0,711 | -2,0 | -4,0 | DIA, IWM, SPY |
| motor | pares | margen-0.75 | -2,8 | +12,1 | +1,3 | +9,2 | +0,92 | 0,800 | -4,3 | -5,9 | DIA, IWM, QQQ |
| motor | libre | sma-180 | -3,4 | +25,8 | -13,9 | +22,4 | +0,39 | 0,970 | +7,4 | -13,8 | DIA, IWM, QQQ |
| motor | libre | **sma-200** | +12,6 | +16,9 | -19,9 | +29,4 | +0,25 | 0,983 | -1,6 | -22,7 | DIA, IWM, QQQ |
| motor | libre | sma-220 | +22,1 | +27,5 | -13,9 | +49,7 | +0,39 | 0,969 | +9,1 | -12,0 | DIA, IWM |
| motor | libre | previos-1 | -0,4 | -46,0 | -25,7 | -46,4 | -1,26 | 1,000 | -62,7 | -72,1 | - |
| motor | libre | **previos-2** | -0,7 | -15,3 | -29,3 | -16,0 | -0,31 | 1,000 | -34,6 | -44,5 | DIA, IWM, QQQ |
| motor | libre | previos-3 | +29,4 | +9,2 | -13,6 | +38,6 | +0,15 | 0,991 | -10,3 | -22,0 | DIA, IWM, QQQ |
| motor | libre | margen-0.25 | +1,3 | +3,0 | +22,0 | +4,3 | +0,11 | 0,992 | -15,2 | -14,7 | IWM, SPY |
| motor | libre | **margen-0.5** | -22,6 | -13,9 | +20,7 | -36,6 | -0,41 | 1,000 | -34,0 | -33,7 | IWM, QQQ |
| motor | libre | margen-0.75 | -19,0 | +21,0 | +32,4 | +2,0 | +0,48 | 0,952 | -1,0 | -5,3 | DIA, IWM, QQQ |
| motor | libre-largos | sma-180 | +12,7 | +20,0 | -3,0 | +32,7 | +0,28 | 0,981 | -1,1 | -24,1 | DIA, IWM, QQQ |
| motor | libre-largos | **sma-200** | +31,0 | +9,0 | -9,1 | +40,0 | +0,12 | 0,991 | -12,1 | -35,1 | DIA, IWM |
| motor | libre-largos | sma-220 | +38,0 | +22,9 | +0,3 | +61,0 | +0,31 | 0,979 | +1,9 | -21,2 | DIA, IWM |
| motor | libre-largos | previos-1 | +13,7 | -29,3 | -17,2 | -15,6 | -0,72 | 1,000 | -46,3 | -62,9 | DIA, IWM |
| motor | libre-largos | **previos-2** | +14,6 | -2,4 | -13,9 | +12,2 | -0,05 | 0,997 | -20,6 | -37,7 | DIA, IWM, QQQ |
| motor | libre-largos | previos-3 | +75,7 | +24,6 | +0,8 | +100,4 | +0,37 | 0,972 | +2,8 | -16,2 | DIA, IWM, QQQ |
| regular | pares | sma-180 | +17,6 | +35,9 | +7,8 | +53,5 | +0,69 | 0,895 | +22,4 | +9,6 | DIA, IWM, QQQ, SPY |
| regular | pares | **sma-200** | +25,4 | +31,0 | +6,4 | +56,4 | +0,59 | 0,925 | +17,5 | +4,7 | DIA, IWM, QQQ |
| regular | pares | sma-220 | +34,9 | +37,0 | +8,9 | +71,9 | +0,67 | 0,902 | +23,6 | +10,7 | DIA, IWM |
| regular | pares | previos-1 | -9,7 | -30,1 | -10,2 | -39,9 | -1,03 | 1,000 | -41,4 | -45,6 | IWM |
| regular | pares | **previos-2** | +31,4 | -3,5 | -6,2 | +28,0 | -0,08 | 0,998 | -22,0 | -25,7 | DIA, IWM |
| regular | pares | previos-3 | +51,4 | +13,1 | -0,1 | +64,5 | +0,25 | 0,983 | -5,4 | -11,2 | DIA, IWM, QQQ |
| regular | pares | margen-0.25 | +12,3 | +9,2 | +2,5 | +21,6 | +1,62 | 0,364 | -1,6 | -1,9 | IWM, SPY |
| regular | pares | **margen-0.5** | -0,8 | +5,7 | +0,8 | +5,0 | +0,60 | 0,920 | -4,5 | -4,6 | IWM, SPY |
| regular | pares | margen-0.75 | -9,8 | +9,1 | +5,7 | -0,7 | +0,77 | 0,865 | -3,9 | -6,1 | DIA, IWM, SPY |
| regular | libre | sma-180 | -42,5 | +13,1 | -9,8 | -29,3 | +0,18 | 0,988 | -12,9 | -29,6 | DIA, QQQ |
| regular | libre | **sma-200** | -20,2 | +14,1 | -10,5 | -6,2 | +0,19 | 0,988 | -11,9 | -28,6 | DIA, QQQ |
| regular | libre | sma-220 | -6,6 | +24,2 | -5,2 | +17,6 | +0,32 | 0,978 | -2,2 | -18,5 | DIA, IWM, QQQ |
| regular | libre | previos-1 | -34,8 | -56,8 | -31,8 | -91,6 | -1,47 | 1,000 | -82,4 | -87,0 | DIA |
| regular | libre | **previos-2** | -47,4 | -37,1 | -41,2 | -84,5 | -0,68 | 1,000 | -66,0 | -69,0 | DIA, QQQ |
| regular | libre | previos-3 | +2,3 | -6,6 | -29,6 | -4,3 | -0,10 | 0,998 | -35,7 | -42,5 | DIA, QQQ |
| regular | libre | margen-0.25 | -7,0 | +21,8 | +34,4 | +14,9 | +0,64 | 0,909 | +0,2 | +2,2 | DIA, IWM, QQQ |
| regular | libre | **margen-0.5** | -62,5 | +26,0 | +32,7 | -36,5 | +0,65 | 0,907 | +0,4 | -1,8 | DIA, IWM, QQQ |
| regular | libre | margen-0.75 | -85,0 | +41,7 | +34,2 | -43,3 | +1,01 | 0,755 | +16,2 | +7,8 | DIA, IWM, QQQ |
| regular | libre-largos | sma-180 | -31,0 | +18,7 | +2,3 | -12,3 | +0,25 | 0,983 | -11,3 | -30,3 | DIA, IWM, QQQ |
| regular | libre-largos | **sma-200** | -6,6 | +17,6 | +1,6 | +11,0 | +0,23 | 0,985 | -12,5 | -31,5 | DIA, IWM, QQQ |
| regular | libre-largos | sma-220 | +4,8 | +30,7 | +9,9 | +35,5 | +0,39 | 0,969 | +0,2 | -18,4 | DIA, IWM, QQQ |
| regular | libre-largos | previos-1 | -34,5 | -43,9 | -28,0 | -78,5 | -1,04 | 1,000 | -69,6 | -79,5 | DIA |
| regular | libre-largos | **previos-2** | -23,8 | -11,6 | -29,1 | -35,4 | -0,18 | 0,999 | -42,6 | -62,3 | DIA, IWM, QQQ |
| regular | libre-largos | previos-3 | +55,8 | +37,7 | -6,4 | +93,4 | +0,50 | 0,947 | +2,6 | -20,7 | DIA, IWM, QQQ |

### Por ETF y dirección (modelo regular, R total)


**desc**

| Variante | Vista | QQQ | SPY | IWM | DIA | Largos | Cortos | Total |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| base | base | +63,2 | +35,6 | +58,1 | +2,9 | +201,0 | -41,1 | +159,9 |
| sma-200 | pares | +74,7 | +55,0 | +21,9 | +33,7 | +201,0 | -15,8 | +185,2 |
| sma-200 | libre | +58,3 | +38,5 | +40,3 | +2,5 | +153,8 | -14,2 | +139,6 |
| sma-200 | libre-largos | +60,6 | +41,5 | +49,6 | +1,6 | +167,5 | -14,2 | +153,3 |
| previos-2 | pares | +77,5 | +43,2 | +33,0 | +37,5 | +201,0 | -9,7 | +191,3 |
| previos-2 | libre | +51,4 | +21,6 | +36,3 | +3,1 | +170,9 | -58,5 | +112,4 |
| margen-0.5 | pares | +63,8 | +41,3 | +44,7 | +9,3 | +205,8 | -46,6 | +159,1 |
| margen-0.5 | libre | +35,3 | +10,9 | +53,7 | -2,4 | +166,8 | -69,4 | +97,4 |

**valid**

| Variante | Vista | QQQ | SPY | IWM | DIA | Largos | Cortos | Total |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| base | base | +16,8 | +31,4 | +2,5 | -11,6 | +87,3 | -48,2 | +39,1 |
| sma-200 | pares | +22,0 | +28,8 | +9,7 | +9,6 | +87,3 | -17,2 | +70,1 |
| sma-200 | libre | +31,2 | +11,9 | +0,5 | +9,7 | +73,1 | -19,9 | +53,2 |
| sma-200 | libre-largos | +30,3 | +4,2 | +12,8 | +9,4 | +76,6 | -19,9 | +56,7 |
| previos-2 | pares | +15,5 | +16,1 | +13,1 | -9,0 | +87,3 | -51,6 | +35,7 |
| previos-2 | libre | +21,5 | -9,8 | -6,7 | -3,0 | +76,7 | -74,6 | +2,0 |
| margen-0.5 | pares | +10,7 | +32,5 | +13,8 | -12,2 | +89,3 | -44,4 | +44,9 |
| margen-0.5 | libre | +44,4 | -1,8 | +17,4 | +5,1 | +83,9 | -18,8 | +65,1 |

**todo**

| Variante | Vista | QQQ | SPY | IWM | DIA | Largos | Cortos | Total |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| base | base | +80,0 | +67,1 | +60,5 | -8,6 | +288,3 | -89,3 | +199,0 |
| sma-200 | pares | +96,7 | +83,8 | +31,6 | +43,2 | +288,3 | -32,9 | +255,3 |
| sma-200 | libre | +89,5 | +50,4 | +40,8 | +12,2 | +226,9 | -34,1 | +192,8 |
| sma-200 | libre-largos | +90,9 | +45,6 | +62,4 | +11,1 | +244,1 | -34,1 | +210,0 |
| previos-2 | pares | +93,1 | +59,3 | +46,0 | +28,5 | +288,3 | -61,3 | +226,9 |
| previos-2 | libre | +72,9 | +11,8 | +29,7 | +0,1 | +247,6 | -133,2 | +114,5 |
| margen-0.5 | pares | +74,5 | +73,9 | +58,5 | -2,9 | +295,0 | -91,0 | +204,0 |
| margen-0.5 | libre | +79,6 | +9,1 | +71,1 | +2,7 | +250,7 | -88,2 | +162,5 |

### Referencias fuera de la familia (simulación completa)

| Modelo | Variante | Contra | ΔR desc | ΔR valid | ΔR 12m | ΔR todo | t todo | Caída todo (R) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| motor | sin-trail | base | +53,8 | +80,6 | +41,3 | +134,4 | +1,42 | 37,5 |
| motor | pasada | base | -14,7 | -20,5 | -3,7 | -35,1 | -0,90 | 68,1 |
| motor | margen-0.25-pasada | pasada | +63,4 | +7,6 | +15,2 | +71,0 | +1,59 | 65,3 |
| motor | margen-0.5-pasada | pasada | +17,9 | +1,6 | +19,9 | +19,5 | +0,37 | 86,4 |
| motor | margen-0.75-pasada | pasada | +0,7 | +40,0 | +37,5 | +40,8 | +0,60 | 103,3 |
| regular | sin-trail | base | +67,6 | +64,7 | +40,5 | +132,4 | +1,21 | 55,3 |
| regular | pasada | base | +1,1 | -9,7 | +9,5 | -8,6 | -0,21 | 74,8 |
| regular | margen-0.25-pasada | pasada | +47,6 | +8,6 | +13,4 | +56,1 | +1,28 | 65,3 |
| regular | margen-0.5-pasada | pasada | -26,9 | +17,2 | +11,1 | -9,7 | -0,16 | 93,1 |
| regular | margen-0.75-pasada | pasada | -58,1 | +55,3 | +29,9 | -2,8 | -0,04 | 109,4 |

### Descomposición de la ejecución (solo la base)

| Cambio | Contra | R total todo | ΔR desc | ΔR valid | ΔR todo | t todo |
|---|---|---:|---:|---:|---:|---:|
| motor+rth | motor | +181,0 | +108,0 | +21,2 | +129,3 | +2,14 |
| motor+signal_target | motor | +43,3 | -17,0 | +8,5 | -8,5 | -0,65 |
| motor+fill13 | motor | +56,1 | +10,2 | -5,9 | +4,3 | +0,43 |
| motor+liq1530 | motor | +51,6 | -0,0 | -0,1 | -0,1 | -1,72 |
| regular-rth | regular | +48,8 | -114,6 | -35,7 | -150,2 | -2,52 |
| regular-signal_target | regular | +189,6 | +13,6 | -23,0 | -9,4 | -0,70 |
| regular-fill13 | regular | +189,1 | -13,7 | +3,8 | -9,9 | -0,85 |
| regular-liq1530 | regular | +199,2 | +0,0 | +0,2 | +0,2 | +1,28 |

### Estadística, sensibilidad y concentración

| Período | Reality Check, 36 contrastes (meses sueltos / bloques de 3 meses) | Con los 12 exploratorios (48) | t máximo |
|---|---|---|---|
| Descubrimiento | 0,469 / 0,443 | 0,484 / 0,456 | 1,56 |
| Validación | 0,415 / 0,343 | 0,438 / 0,364 | 1,62 |
| Últimos 12 meses | 0,196 / 0,161 | 0,220 / 0,163 | 1,99 |
| Todo | 0,229 / 0,202 | 0,242 / 0,213 | 2,01 |

- **p ajustado en validación de los tres centros:** entre 0,71 y 1,00 en las cuatro combinaciones de modelo y vista. Ninguno se acerca a 0,05.
- **Vecinos de H1:**
  - en la vista pareada, los tres (180, 200, 220) son positivos en descubrimiento y en validación con ambos modelos;
  - en la simulación completa del modelo regular, los tres son negativos en descubrimiento;
  - la señal pareada es estable, pero no se traduce en una mejora operable.
- **Vecinos de H2:**
  - margen 0,25R es el único positivo en la vista pareada en ambos tramos y ambos modelos, pero en la simulación completa es casi cero con el motor y negativo en descubrimiento con el regular (−7,0R);
  - 0,5 y 0,75 empeoran en la simulación completa en 10 años.
- **Vecinos de H3:**
  - con 1 índice empeora en todo;
  - con 3 índices es positivo en la vista pareada, pero negativo en la simulación completa de validación del modelo regular (−6,6R);
  - sin las 5 mejores operaciones, en validación es negativo en la mayoría de las combinaciones.
- **Concentración:** sin las 5 mejores contribuciones y sin los 5 mejores días, ninguno de los tres centros queda positivo en todas las combinaciones. H1 en la vista pareada regular de validación pasa de +31,0R a +17,5R y +4,7R.

## 9. Cartera (reglas monetarias de `orb_portfolio.py`)

Modelo regular, simulación completa. Riesgo 0,25% del capital cerrado por operación, máximo 25% por posición, máximo 100% invertido, interés compuesto. Curva diaria **marcada a mercado** al cierre regular. Comprar y mantener: solo precio, sin dividendos (QQQ rinde cerca de 0,6% al año en dividendos y SPY cerca de 1,4%). No se cuentan intereses por el efectivo no invertido de la estrategia.

| Cartera | Rentab. acumulada | CAGR | Caída máx. | Sharpe | Sortino | Calmar | Exposición media | Años positivos | Desc. (caída) | Valid. (caída) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Actual | +42,6% | +3,62% | 11,2% | 0,57 | 0,86 | 0,32 | 60,7% | 45% | +42,0% (11,2%) | +0,5% (8,8%) |
| Actual sin trailing (referencia) | +66,3% | +5,22% | 7,5% | 0,97 | 1,54 | 0,70 | 53,0% | 73% | +46,4% (7,5%) | +13,6% (6,2%) |
| SMA200 para cortos (H1) | +55,6% | +4,52% | 13,1% | 0,63 | 0,93 | 0,34 | 39,1% | 82% | +23,7% (13,1%) | +25,7% (8,8%) |
| SMA200, sin perder largos (exploratorio) | +78,4% | +5,97% | 14,0% | 0,74 | 1,10 | 0,42 | 43,9% | 91% | +24,6% (14,0%) | +43,2% (12,6%) |
| Margen 0,5R (H2) | +42,7% | +3,62% | 14,2% | 0,58 | 0,88 | 0,26 | 59,7% | 64% | +30,6% (14,2%) | +9,3% (6,8%) |
| 2 índices bajistas antes (H3) | +26,6% | +2,38% | 11,6% | 0,38 | 0,55 | 0,21 | 45,0% | 64% | +15,3% (10,3%) | +9,8% (11,6%) |
| Actual, trailing en cada pasada (como el bot) | +33,8% | +2,95% | 14,7% | 0,45 | 0,67 | 0,20 | 62,0% | 45% | +37,2% (14,7%) | −2,5% (12,0%) |
| Margen 0,5R, trailing en cada pasada | +39,9% | +3,42% | 18,3% | 0,54 | 0,80 | 0,19 | 60,7% | 55% | +33,9% (18,3%) | +4,5% (9,5%) |
| Comprar y mantener QQQ | +431,5% | +18,20% | 35,6% | 0,84 | 1,19 | 0,51 | 100% | 73% | +132,8% (35,5%) | +128,4% (22,9%) |
| Comprar y mantener SPY | +209,8% | +11,98% | 34,2% | 0,71 | 1,00 | 0,35 | 100% | 73% | +72,7% (34,2%) | +79,4% (19,0%) |

Rentabilidad anual (%). 2016 solo incluye diciembre:

| Cartera | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Actual | −0,6 | −3,5 | +17,8 | −5,0 | +9,8 | +9,2 | +11,9 | −0,4 | −2,2 | +4,4 | −2,6 |
| Sin trailing (ref.) | −0,6 | +1,1 | +13,2 | +0,6 | +20,7 | −1,1 | +8,9 | +4,5 | −3,2 | +6,2 | +4,0 |
| SMA200 (H1) | −0,7 | +4,1 | +4,8 | +2,5 | +2,0 | +5,6 | +5,0 | +11,0 | +8,1 | +7,2 | −3,6 |
| SMA200 sin perder largos (expl.) | −0,7 | +4,9 | +5,1 | +1,9 | +1,5 | +7,7 | +3,6 | +10,6 | +14,4 | +11,1 | +0,4 |
| Margen 0,5R (H2) | −0,5 | −4,8 | +16,7 | −8,7 | +14,6 | +1,3 | +12,7 | +0,2 | −0,4 | +3,4 | +4,8 |
| 2 índices (H3) | −1,4 | −0,6 | +1,3 | +3,9 | +7,0 | +5,4 | −1,1 | +4,8 | +5,8 | +9,9 | −9,7 |
| QQQ | −1,6 | +31,4 | −1,0 | +37,8 | +47,5 | +26,8 | −33,0 | +53,7 | +24,8 | +20,2 | +4,3 |
| SPY | −1,8 | +19,4 | −6,3 | +28,7 | +16,1 | +27,0 | −19,5 | +24,3 | +23,3 | +16,4 | +3,5 |

**Cómo leerla:**
- **Exposición:** la estrategia está invertida en promedio entre 39% y 62% del capital, y comprar y mantener el 100%.
- **Riesgo efectivo menor al nominal:** el 80% de las entradas de la cartera actual se recortan por el tope del 25% por posición (2.916 de 3.643), porque con stops de menos del 1% el 0,25% de riesgo pediría más del 25% del capital.
- **Contra comprar y mantener:** la estrategia cae mucho menos (11% contra 34-36%), pero rinde muy por debajo de comprar QQQ o SPY. En Sharpe, la cartera actual tampoco los supera (0,57 contra 0,84 y 0,71); la referencia sin trailing sí (0,97).
- **H1 en cartera:** gana más que la actual (+55,6% contra +42,6%), pero con más caída (13,1% contra 11,2%) y sin significancia en R.
- **La versión exploratoria de H1:** da +78,4%, pero no tiene prueba estadística y se definió después de ver resultados. No debe usarse para decidir.
- **Esta etapa no se usó para optimizar parámetros.**

## 10. Curvas

![Capital marcado a mercado y caída, modelo regular](orb_context_curves.svg)

`orb_context_curves.svg`: capital marcado a mercado (base 100, escala logarítmica) y caída desde el máximo, con cierres de mes.

## 11. Ejecuciones de GitHub Actions

| Corrida | Código | Uso |
|---|---|---|
| [48869667818](https://github.com/TomasFouyet/day-trader-skill/actions/runs/48869667818) | `main` (estudio intradía) | Referencia histórica |
| [49790260889](https://github.com/TomasFouyet/day-trader-skill/actions/runs/49790260889) | `5351750`, implementación original de ChatGPT | Comprobar que corre; los mismos ΔR de las 36 variantes que la final |
| [49791381805](https://github.com/TomasFouyet/day-trader-skill/actions/runs/49791381805) | `9e838ca` | Reemplazada: descomposición duplicada |
| [49792407326](https://github.com/TomasFouyet/day-trader-skill/actions/runs/49792407326) | `284b956` | Descomposición corregida |
| [49793722627](https://github.com/TomasFouyet/day-trader-skill/actions/runs/49793722627) | `64df91b` | **Final**: con la vista exploratoria. Todas las cifras de este informe |

## 12. Recomendación concreta para el bot

1. **No implementar H1, H2 ni H3.**
2. **Apagar el stop que sigue a la caja anterior (`trail_prev_box = False`) y volver al resto en breakeven por hasta 20 sesiones.** Es la única recomendación de cambio:
   - Esa regla no estaba en el backtest validado, se agregó a mano.
   - El bot la ejecuta peor que el backtest, en cada pasada.
   - Quitarla mejora en descubrimiento y en validación, en ambos modelos, en tres estudios distintos.
   - No es significativo (t 1,2 a 1,4), así que no es una mejora demostrada. Pero apagarla reduce complejidad y vuelve a la regla probada, no agrega un filtro nuevo.
   - Si se prefiere mantenerla, que se revise una sola vez al día desde las 09:55, como el backtest.
3. **No tocar los cortos todavía.** Pierden en todos los períodos, pero H1 no logró eliminarlos de forma operable. Antes de cambiar algo, pre-registrar un estudio de "solo largos" con el modelo regular.
4. **Investigación futura:** usar el modelo regular (salidas solo en horario regular) como base de los estudios, porque es el que corresponde a las órdenes reales del bot.
5. **Antes de adoptar cualquier cambio, probarlo en paper en un período futuro**, porque los resultados de esta década ya se miraron muchas veces.

## 13. Hipótesis adicionales que justifican los resultados

Todas deben pre-registrarse antes de mirar datos nuevos:

| Hipótesis | Por qué aparece | Riesgo |
|---|---|---|
| Solo largos, modelo regular | Largos +288,3R contra cortos −89,3R en 10 años; los cortos pierden en descubrimiento, validación y los últimos 12 meses | Medio: 10 años mayormente alcistas favorecen los largos |
| Sin trailing de caja con modelo regular, como regla principal | Mejora en los dos tramos y en ambos modelos, también en cartera (Sharpe 0,97 contra 0,57) | Medio: ya se probó varias veces en esta década, así que exige un período futuro |
| Por qué H1 funciona en la vista pareada y no en la completa | Los cortos eliminados pierden, pero los largos de la simulación completa bajan su R/op (0,151 → 0,091). Hay que entender el efecto de ocupación | Alto: es un efecto de composición, no un mecanismo de mercado |
| Stops en horario extendido como riesgo operativo | Explican +129R a +150R | Bajo: es ejecución, no estrategia. Basta verificar que el bot nunca ponga stops con `extended_hours` |

## Modificaciones realizadas en la rama

- `trader-analyst/orb_context.py`:
  - `walk` propio que guarda la vela del 70% y puede seguir el stop como el bot;
  - referencias fuera de la familia;
  - descomposición de la ejecución;
  - vista exploratoria `libre-largos` y Reality Check con 48 contrastes;
  - profit factor, Sharpe anualizado y duración;
  - etapa de cartera con curva marcada a mercado y comprar y mantener;
  - línea `@@ORBCONTEXT@@` con las curvas mensuales en %;
  - robustez de `load()`.
- `tests/test_orb_context.py`: 5 tests nuevos y ajustes a los existentes.
- `trader-analyst/orb_context_results.md` (este informe) y `trader-analyst/orb_context_curves.svg`.
- `trader-analyst/orb_context.md`: nota de las correcciones.
- No se modificaron `main`, el bot, `trader-broker/` ni ningún workflow de operación. No se colocaron órdenes.
