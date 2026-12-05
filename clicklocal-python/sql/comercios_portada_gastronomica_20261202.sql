-- ClickLocal - Etapa 2: portada propia para comercios gastronómicos.
alter table public.comercios
  add column if not exists portada_gastronomia_url text;

comment on column public.comercios.portada_gastronomia_url is
  'Fotografía de portada gastronómica independiente del catálogo interno.';
