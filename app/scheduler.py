"""Tareas automáticas: sincronizar la bandeja e informes de mañana y tarde."""
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .agent import informes, seguimiento
from .config import settings

log = logging.getLogger("oficina.scheduler")
planificador = BackgroundScheduler(timezone=settings.zona_horaria)


def _hora(valor: str) -> tuple[int, int]:
    h, m = valor.split(":")
    return int(h), int(m)


def _informe(tipo: str) -> None:
    seguimiento.sincronizar()  # el informe siempre sale con la bandeja al día
    informes.generar(tipo)
    log.info("Informe de %s generado", tipo)


def iniciar() -> None:
    planificador.add_job(seguimiento.sincronizar, "interval", minutes=settings.sync_cada_minutos,
                         id="sync", max_instances=1, coalesce=True)
    for tipo, valor in (("manana", settings.informe_hora_manana), ("tarde", settings.informe_hora_tarde)):
        h, m = _hora(valor)
        # Lunes a sábado; cambia day_of_week si trabajan otros días.
        planificador.add_job(_informe, CronTrigger(day_of_week="mon-sat", hour=h, minute=m),
                             args=[tipo], id=f"informe_{tipo}", max_instances=1, coalesce=True)
    planificador.start()


def proximas_ejecuciones() -> dict:
    return {job.id: job.next_run_time.isoformat() if job.next_run_time else None
            for job in planificador.get_jobs()}
