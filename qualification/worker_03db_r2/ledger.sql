REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE TABLE public.django_migrations(app varchar(255),name varchar(255));
INSERT INTO public.django_migrations VALUES ('ai_ledger','0002_productionimageusage');
CREATE TABLE public.ai_ledger_budgetreservation(id integer PRIMARY KEY,status varchar(10),environment varchar(20));
INSERT INTO public.ai_ledger_budgetreservation VALUES
 (1,'reserved','staging'),(2,'uncertain','staging'),(3,'reserved','production');
GRANT USAGE ON SCHEMA public TO lab_reader;
GRANT SELECT ON public.django_migrations,public.ai_ledger_budgetreservation TO lab_reader;
