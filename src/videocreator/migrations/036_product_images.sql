-- Migration 036: reference images list per product under media/products/<id>/
ALTER TABLE products ADD COLUMN images_json TEXT NOT NULL DEFAULT '[]';
