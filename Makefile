PYTHON ?= python3

.PHONY: install run-proxy run-backend run-client

install:
	$(PYTHON) -m pip install -r requirements.txt

run-proxy:
	$(PYTHON) proxy.py

run-backend:
	$(PYTHON) backend.py

run-client:
	$(PYTHON) client.py
	