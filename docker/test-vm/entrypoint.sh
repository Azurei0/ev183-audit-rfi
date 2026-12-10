#!/bin/sh
set -eu

mkdir -p /run/sshd /home/ansible/.ssh

if [ -f /seed/authorized_keys ]; then
    install -m 700 -o ansible -g ansible -d /home/ansible/.ssh
    install -m 600 -o ansible -g ansible /seed/authorized_keys /home/ansible/.ssh/authorized_keys
fi

if [ -n "${ANSIBLE_PASSWORD:-}" ]; then
    echo "ansible:${ANSIBLE_PASSWORD}" | chpasswd
fi

exec /lib/systemd/systemd
