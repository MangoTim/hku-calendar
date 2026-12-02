# The PROD site

One folder, one virtual machine. Copy this folder to the PROD VM, run
`sudo bash install.sh` on it, and the host is ready for the pipeline to
deploy the application into it.

    HOST      192.168.147.112
    USER      rhai
    PORT      8093
    DATABASE  engg_intranet   (role engg_prod) on 127.0.0.1 — this host's own PostgreSQL
    ENV FILE  /home/rhai/hku-intranet/env.list   (mode 0600)

## What is in this folder

    site.conf            what this environment is. install.sh reads it.
    install.sh           the one-shot host installer. Run it as root.
    env.list.template    the environment file template. The secrets go here.
    pg-init.d/           the database's first-boot script.
    pipeline_ssh.pub     the pipeline's public key, so Ansible can drive
                         this host.
    ci-host-pin.sh       keeps the CI host's ARP entry pointing at the CI
                         host. See "The CI host" below.

## Install

    sudo bash install.sh

It creates the site user, enables linger, creates the directories, installs
the SSH key, opens the port, writes the environment file, and starts this
host's own PostgreSQL container with its own database and its own role.

It is idempotent — run it again and it changes only what it has to.

## The CI host

The site pulls its image from the CI host, so it has to be able to reach
that address. On a LAN where a SECOND machine also answers for the CI
host's address, the kernel keeps whichever ARP reply arrived last — and
roughly half the time that is the wrong machine. The pull then fails with a
refused or timed out connection, and the pipeline reports a failure that
has nothing to do with the image.

`ci-host-pin.sh` asks the LAN who answers, tries each of them until one
actually serves the registry, and pins the neighbour entry to that one. It
runs at every boot as `hku-ci-host-pin.service`, and it re-learns the
address if the CI host is ever rebuilt.

Check it:

    systemctl status hku-ci-host-pin.service
    ip neigh show <CI_HOST>

Remove `CI_HOST` from `site.conf` and nothing is installed — a site on a
LAN without the conflict never needs it.


## After the install

The application is NOT installed by this script. The pipeline installs it, from
the image it built, scanned and pushed. The deploy step for this site is:

    ansible-playbook -i inventory.ini deploy.yml \
        -e intranet_target=intranet_prod \
        -e intranet_image=<registry>/hku-intranet:<tag>

Check the database:

    podman exec hku-postgres-prod /usr/local/bin/psql \
        --username engg_prod --dbname engg_intranet -c '\l'

## The secrets

    /home/rhai/hku-intranet/env.list   the application's environment file — the database
                      password, the Entra client secret, the cookie secret
    /home/rhai/hku-intranet/db.env    the database's own bootstrap — the superuser password

Both are mode 0600 and both stay on this host. Neither is ever copied from
another site, and neither ever travels through Jenkins.

The password for the application database role is generated on the first run
and written to BOTH files, so the two always agree. To choose it yourself:

    sudo DB_PASSWORD='...' SSO_COOKIE_SECRET='...' bash install.sh
