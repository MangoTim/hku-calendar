# The three site bundles

One folder per environment. Each one is self-contained: copy it to the
matching virtual machine and run `install.sh` on it.

    dev/    the development site, and the CI host
    uat/    the user-acceptance site
    prod/   the production site

## Why the folders are split, and what is NOT split

The APPLICATION lives at the root of the repository, once. The application is
the same code in all three environments — what differs is the CONFIG, so
only the config is split. Three copies of the application would drift, and
the drift would be invisible until a promotion shipped the wrong code.

What is split, and belongs in these folders:

    the port and the database name
    the database role and its password
    the cookie secret and the Entra settings
    the container and service names
    the firewall rule

## The shape of an on-prem install

    1. copy the repository to the customer's server
    2. copy sites/<environment>/ to the matching VM
    3. on the VM:  sudo bash install.sh
    4. run the pipeline, or copy the image across and start the unit

Step 3 needs no network access to anything but the container registry, and
no credential from this repository — every secret is generated on the host
or supplied by the operator.

## The three hosts

        dev   192.168.147.110  user dev   port 8096  engg_intranet_dev (role engg_dev)  — its own PostgreSQL on the host
    uat   192.168.147.111  user uat   port 8097  engg_intranet_uat (role engg_uat)  — its own PostgreSQL on the host
    prod  192.168.147.112  user rhai  port 8093  engg_intranet (role engg_prod)  — its own PostgreSQL on the host

The CI stack (Jenkins, the image registry, Trivy) lives on the DEV host.
That is deliberate: the pipeline builds and pushes images, which is untrusted
work, so it must not sit on the host that holds production data.
