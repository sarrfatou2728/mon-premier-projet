create table if not exists public.subscriptions (
    user_id uuid primary key references auth.users (id) on delete cascade,
    subscription_status text not null default 'inactive',
    stripe_customer_id text,
    stripe_subscription_id text,
    updated_at timestamptz not null default now()
);

alter table public.subscriptions enable row level security;

grant select on public.subscriptions to authenticated;
grant all on public.subscriptions to service_role;

drop policy if exists "Users can read their own subscription" on public.subscriptions;
create policy "Users can read their own subscription"
    on public.subscriptions
    for select
    to authenticated
    using (auth.uid() = user_id);
