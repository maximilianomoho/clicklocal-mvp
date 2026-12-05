begin;

alter table public.beneficios
  add column permite_delivery boolean not null default true,
  add column permite_retiro boolean not null default true,
  add column permite_presencial boolean not null default true,
  add column hasta_agotar_stock boolean not null default false,
  add column mostrar_cuenta_regresiva boolean not null default false;

alter table public.beneficios
  add constraint beneficios_modalidades_check check (
    permite_delivery or permite_retiro or permite_presencial
  );

commit;
