provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project = "m2m-api-auth-reference"
      Purpose = "reference-demo"
    }
  }
}

provider "archive" {}
provider "random" {}
