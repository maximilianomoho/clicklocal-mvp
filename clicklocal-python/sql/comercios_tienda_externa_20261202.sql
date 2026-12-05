-- ClickLocal - Etapa 1: configuración común de tienda o menú externo.
-- Migración aditiva. No modifica el comportamiento de comercios existentes.
alter table public.comercios
  add column if not exists tienda_externa_habilitada boolean not null default false,
  add column if not exists tienda_externa_url text;

alter table public.comercios
  drop constraint if exists comercios_tienda_externa_habilitada_url_check;
alter table public.comercios
  add constraint comercios_tienda_externa_habilitada_url_check
  check (not tienda_externa_habilitada or nullif(btrim(tienda_externa_url), '') is not null);

comment on column public.comercios.tienda_externa_habilitada is
  'Habilita el destino externo común del comercio. Deshabilitado por defecto.';
comment on column public.comercios.tienda_externa_url is
  'URL HTTPS única de la tienda o menú externo, validada por la aplicación.';
