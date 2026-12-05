-- Rollback de ClickLocal - Etapa 2: portada gastronómica.
alter table public.comercios
  drop column if exists portada_gastronomia_url;
