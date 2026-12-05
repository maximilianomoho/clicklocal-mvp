begin;

alter table public.beneficios
  add column permite_efectivo boolean not null default true,
  add column permite_transferencia boolean not null default true,
  add column permite_debito boolean not null default false,
  add column permite_credito boolean not null default false;

alter table public.beneficios
  add constraint beneficios_formas_pago_check check (
    permite_efectivo or permite_transferencia or permite_debito or permite_credito
  );

commit;
