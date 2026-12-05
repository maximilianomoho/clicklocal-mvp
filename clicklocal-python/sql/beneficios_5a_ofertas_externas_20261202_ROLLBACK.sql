begin;

alter table public.beneficios
  drop constraint if exists beneficios_oferta_externa_datos_check,
  drop column if exists oferta_precio_original,
  drop column if exists oferta_nombre,
  drop column if exists oferta_imagen_url,
  drop column if exists oferta_externa;

commit;
