-- AUD-5: which edition the bank metadata (name, country, finrep) comes from. The newest edition decides;
-- an older edition never overwrites it. Existing rows are given the newest loaded edition (they were written
-- by imports in chronological order), a bank without metadata stays NULL.
ALTER TABLE bank ADD COLUMN IF NOT EXISTS metadata_edition text;
UPDATE bank SET metadata_edition = (
    SELECT i.edition_label FROM import_batch i WHERE i.status = 'loaded'
    ORDER BY array_position(ARRAY['2015','2016','2017','2018','2019','2020S','2020A','2021','2022','2023','2024','2025'],
                            i.edition_label) DESC NULLS LAST, i.import_id DESC LIMIT 1)
WHERE name IS NOT NULL AND metadata_edition IS NULL;
