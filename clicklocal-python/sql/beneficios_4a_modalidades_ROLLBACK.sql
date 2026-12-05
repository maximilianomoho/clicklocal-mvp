begin;

alter table public.beneficios
  drop constraint if exists beneficios_modalidades_check,
  drop column if exists mostrar_cuenta_regresiva,
  drop column if exists hasta_agotar_stock,
  drop column if exists permite_presencial,
  drop column if exists permite_retiro,
  drop column if exists permite_delivery;

commit;
