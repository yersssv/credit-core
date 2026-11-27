.PHONY: install train samples run test docker
install:
	pip install -r requirements.txt
train:                 ## retrain the demo model on synthetic data
	PYTHONPATH=src python -m scp.scoring.training
samples:               ## regenerate sample bank statements
	python scripts/make_sample_statement.py
run:
	PYTHONPATH=src uvicorn scp.main:app --reload --port 8000
test:
	PYTHONPATH=src python -m pytest
docker:
	docker compose up --build
