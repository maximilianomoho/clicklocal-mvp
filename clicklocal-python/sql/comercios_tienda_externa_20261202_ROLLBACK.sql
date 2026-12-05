-- Rollback de ClickLocal - Etapa 1: tienda o menú externo.
alter table public.comercios
  drop constraint if exists comercios_tienda_externa_habilitada_url_check;
alter table public.comercios
  drop column if exists tienda_externa_url,
  drop column if exists tienda_externa_habilitada;
