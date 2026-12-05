begin;

alter table public.beneficios
  add column oferta_externa boolean not null default false,
  add column oferta_imagen_url text,
  add column oferta_nombre text,
  add column oferta_precio_original numeric;

alter table public.beneficios
  add constraint beneficios_oferta_externa_datos_check check (
    (not oferta_externa and oferta_imagen_url is null and oferta_nombre is null
      and oferta_precio_original is null)
    or
    (oferta_externa and tipo_objetivo = 'comercio'
      and btrim(oferta_imagen_url) <> ''
      and btrim(oferta_nombre) <> '' and char_length(oferta_nombre) <= 120
      and oferta_precio_original > 0)
  );

commit;
