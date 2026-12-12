-- Rollback Web Push comercial V1. Ejecutar sólo con autorización explícita.
begin;
drop table if exists public.comercio_push_eventos;
drop table if exists public.comercio_push_suscripciones;
commit;
