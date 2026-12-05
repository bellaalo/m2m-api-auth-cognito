.PHONY: test fmt validate

test:
	python3 -m pytest

fmt:
	terraform -chdir=infra fmt -recursive

validate: fmt
	terraform -chdir=infra init -backend=false
	terraform -chdir=infra validate
