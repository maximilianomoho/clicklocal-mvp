begin;

alter table public.beneficios
  drop constraint if exists beneficios_formas_pago_check,
  drop column if exists permite_credito,
  drop column if exists permite_debito,
  drop column if exists permite_transferencia,
  drop column if exists permite_efectivo;

commit;
