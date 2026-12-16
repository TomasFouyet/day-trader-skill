# Caja de las 09:00 · protocolo de investigación

En **Actions → Investigacion (resultados) → Run workflow** elegir la rama que contiene el estudio y seleccionar `contexto-caja`. Se ignora `caja_args` para evitar que sus valores por defecto reduzcan la muestra a dos ETF y cinco años. En una copia local con las cuatro series de `orb_study` se puede ejecutar `python3 trader-analyst/orb_context.py --offline DIR`. Solo se usan datos de mercado. No hay acceso a la cuenta ni órdenes.

## Punto de partida

La [ejecución histórica de intradía](https://github.com/TomasFouyet/day-trader-skill/actions/runs/48869667818) cubre del 13 de diciembre de 2016 al 11 de diciembre de 2026. La validación empieza el 8 de diciembre de 2022. Las cifras siguientes son antecedentes, no resultados de los filtros nuevos.

| Referencia histórica | N | Ganadoras | R/op | R netas | Caída (R) | Desc. (R) | Valid. (R) | 12 meses (R) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Con seguimiento | 4.218 | 39,95% | +0,0243 | +102,5 | 63,3 | +101,1 | +1,4 | −26,8 |
| Sin seguimiento | 2.221 | 41,78% | +0,0997 | +221,4 | 38,7 | +138,9 | +82,4 | +13,3 |

Con seguimiento, QQQ aportó +86,3R, IWM +18,7R, DIA −1,9R y SPY −0,6R. Los 2.130 largos sumaron +164,8R y los 2.088 cortos −62,3R. Al quitar el seguimiento, la mejora de DIA fue +77,8R, casi dos tercios de la diferencia global. También cambió el conjunto de entradas. La diferencia mensual pareada fue +0,98R, con t de 1,23 y p global de 0,466 entre nueve alternativas. El Sharpe histórico de 0,27 anualiza datos diarios. Este estudio vuelve a calcularlo sobre meses.

## Hipótesis por orden de prioridad

| Prioridad | Hipótesis y mecanismo | Medición predefinida | Riesgo de sobreajuste |
|---|---|---|---|
| 1 | Una venta contra una tendencia alcista amplia puede revertirse al día siguiente. | Cortos solo si el último cierre regular de SPY está bajo su media de 200 sesiones, con vecinos 180 y 220. | Medio. Pocos ciclos bajistas independientes. |
| 2 | Un retroceso al borde de ayer puede expulsar al 30% antes de que continúe la tendencia. | Separar el stop 0,5R del borde previo, con vecinos 0,25 y 0,75R. Nunca alejar un stop ya ajustado ni cruzar el breakeven en contra. | Medio. Puede depender de unas pocas tendencias prolongadas. |
| 3 | Las ventas que empiezan en varios índices podrían persistir más que una caída aislada. | Para cortos, exigir que la primera ruptura de al menos dos de los otros tres ETF haya sido bajista en una vela anterior. Vecinos de uno y tres. | Medio-alto. La secuencia puede diferir entre SIP e IEX. |
| 4 | Una sorpresa de demanda de cobertura podría prolongar la presión vendedora. | En otro estudio, permitir cortos con VIX mayor que VIX3M al cierre anterior. | Alto. Pocos episodios de estrés y solapamiento con la media larga. |
| 5 | La contracción previa podría dar paso a varios días de expansión. | Medir si ayer tuvo el menor rango regular de las últimas siete sesiones, con cuatro como control. | Medio. Reduce mucho la muestra. |
| 6 | Un anuncio de tipos podría revertir la dirección de la mañana. | Excluir solo entradas anteriores al comunicado en jornadas FOMC programadas y conocidas de antemano. | Alto. Pocas fechas. Evitar seleccionar entre calendarios después de ver resultados. |
| 7 | Cuatro señales del mismo lado pueden concentrar una sola exposición al mercado. | Reducir a la mitad el riesgo incremental desde la tercera señal simultáneamente abierta del mismo lado. Evaluar retorno y caída porcentual en cartera. | Medio. Menos exposición puede reducir también la ganancia. |

Solo se prueban las tres primeras, sin cruces. Las demás quedan pendientes de un protocolo independiente. En `orb_losers.py`, `agree_now` cuenta índices fuera de la caja en la misma vela. Aquí importa quién rompió antes, aunque después haya vuelto a la caja. La SMA usa sesiones completas anteriores, sin el cierre del día de entrada. Los filtros afectan solo a cortos y el rechazo termina el día en ese índice.

## Comparación y lectura

- Cuatro ETF, 5 minutos, fechas fijas del antecedente y calentamiento adicional para SPY desde enero de 2016. Datos SIP con `orb_study.fetch`. Se rechaza la caída silenciosa a Yahoo. Se usan OHLC sin corregir aperturas con el cierre posterior de la misma vela.
- Caja de 09:00 a 10:00 NY con al menos tres velas. Sin bloqueo posterior a una pérdida. Se conserva la entrada limitada a 0,15R, el stop opuesto, el parcial de 70% a 1,7R y el máximo de 20 sesiones. Costos de 0,01% por lado. R se mide desde el llenado al stop inicial.
- **Motor** sigue la convención de los estudios para las salidas, incluidas las velas extendidas, el objetivo desde el llenado y la última vela de llenado a las 12:55. **Regular** restringe las salidas a horario regular, fija el objetivo desde la señal, admite únicamente la apertura de las 13:00 para la última oportunidad y aproxima la liquidación del día 20 a las 15:30. Se conserva el premercado para construir la caja. Cada modelo tiene su propia base.
- Ambos usan `orb_shortexit.walk`, que intenta subir el stop una vez por sesión desde las 09:55, o en la primera vela posterior al parcial si ocurre más tarde. Quedan sin simular los reintentos del bot, diferencias de feed, latencia, redondeos, llenados parciales y restricciones monetarias. El motor puede descartar una apertura más allá del stop. En la vela de llenado solo comprueba el stop.
- **Pares** conserva las señales de la base. Una omisión aporta 0R al mes y queda fuera de N y de la tasa de aciertos. Se mide la salida alternativa aunque se solape con otra señal posterior. Es una atribución y no una cartera operable. **Libre** vuelve a recorrer cada índice con su propia disponibilidad y una sola operación abierta. Una salida diferente puede liberar o bloquear otros días.
- Primer 60% de sesiones para descubrimiento y 40% final para validación. Se liquida al final de cada tramo y se reinicia sin exposición. Solo se arrastran indicadores y la caja anterior. El total concatena esos tramos. Por ello y por los ajustes de ejecución la base puede diferir de la histórica. Los últimos 12 meses son doce intervalos consecutivos al mismo día del mes, hasta el cierre final. Son descriptivos y se solapan con validación.
- Las tablas muestran ETF y lado, ganadoras netas, R/op, R netas, caída máxima sobre cohortes diarias de entrada, Sharpe mensual sin anualizar y diferencias pareadas contra la misma base con media y t. Se incluyen meses sin operaciones. Se asigna el resultado completo al mes de entrada como en `orb_timestop.monthly`. No es una curva de valor diario de la cuenta. Si no hay dispersión, se muestra cero para t y Sharpe y el contraste no puede pasar.
- White Reality Check con 5.000 réplicas sobre 9 reglas × 2 modelos × 2 vistas, 36 contrastes simultáneos por período. El p global evalúa el máximo. Para cada centro se calcula además un p ajustado por el máximo t de la familia con bloques circulares de tres meses y los mismos sorteos para todos. Las tablas por lado e índice son descriptivas. El ajuste cubre este estudio, no toda la investigación previa del repositorio.
- Para superar los criterios, el centro y ambos vecinos deben mejorar el total en los dos tramos, vistas y modelos. El centro debe mejorar en los mismos tres o cuatro ETF, seguir positivo al quitar las cinco mejores contribuciones individuales y, por separado, las cinco mejores jornadas de contribución. Se exige p ajustado menor a 0,05 en validación en las cuatro comparaciones del centro. No se selecciona un vecino ganador ni se ajustan parámetros con la validación.
- Ya se conocen resultados agregados de esta década. Incluso si una prueba pasa, corresponde contrastarla con un período futuro independiente en paper antes de adoptar cambios.

## Correcciones posteriores y resultados

Los resultados y la auditoría están en `orb_context_results.md`. Cambios respecto del protocolo original, todos declarados:
- **Vista exploratoria `libre-largos`:** en la simulación completa, un corto rechazado terminaba el día y también eliminaba los largos posteriores. La vista nueva lo corrige y amplía la familia a 48 contrastes.
- **Referencias fuera de la familia:** sin trailing, y el trailing revisado en cada pasada como el bot.
- **Descomposición de las cuatro diferencias de ejecución.**
- **Métricas que faltaban.**
- **Etapa de cartera con curva marcada a mercado.**
