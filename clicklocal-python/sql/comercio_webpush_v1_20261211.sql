-- Migración Web Push comercial V1. Ejecutar sólo con autorización explícita.
-- Las tablas fueron comprobadas como inexistentes antes de preparar este SQL.
begin;
set local lock_timeout = '3s';

create table public.comercio_push_suscripciones (
  id uuid primary key default gen_random_uuid(),
  comercio_id uuid not null references public.comercios(id) on delete cascade,
  endpoint text not null unique,
  p256dh text not null,
  auth text not null,
  activo boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);
create index comercio_push_suscripciones_comercio_activo_idx
  on public.comercio_push_suscripciones (comercio_id, activo);
alter table public.comercio_push_suscripciones enable row level security;
revoke all on table public.comercio_push_suscripciones from anon, authenticated;
grant all on table public.comercio_push_suscripciones to service_role;

create table public.comercio_push_eventos (
  id uuid primary key default gen_random_uuid(),
  comercio_id uuid not null references public.comercios(id) on delete cascade,
  tipo_evento text not null,
  dedupe_key text not null unique,
  created_at timestamptz not null default timezone('utc', now())
);
create index comercio_push_eventos_comercio_fecha_idx
  on public.comercio_push_eventos (comercio_id, created_at);
alter table public.comercio_push_eventos enable row level security;
revoke all on table public.comercio_push_eventos from anon, authenticated;
grant all on table public.comercio_push_eventos to service_role;

commit;
