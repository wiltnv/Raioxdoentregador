-- Onda B: sessão persistente ("Manter conectado"). Rode no staging e, depois, na produção. Seguro rodar de novo.
create table if not exists public.sessoes (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid not null references public.profiles(id) on delete cascade,
  token_hash text not null unique,
  criado_em timestamptz not null default now(),
  ultimo_uso timestamptz,
  expira_em timestamptz not null
);
create index if not exists sessoes_profile_idx on public.sessoes (profile_id);

alter table public.sessoes enable row level security;
grant select, insert, update, delete on public.sessoes to service_role;
revoke all on public.sessoes from anon, authenticated;

-- Conferência: deve listar a tabela com rowsecurity = true
select tablename, rowsecurity from pg_tables where schemaname = 'public' and tablename = 'sessoes';
