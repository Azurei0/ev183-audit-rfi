# Playbook support files

Place files used by playbooks here, for example archives referenced from
`ansible.builtin.copy` with `src: "{{ playbook_dir }}/files/..."`.

## EV183 audit

`secng-1.56.zip` is intentionally **not committed** because it appears to be a
proprietary audit tool. Copy the archive into this folder before running the
`EV183 audit RFI` template:

```text
ansible/files/secng-1.56.zip
```

The playbook stops with a clear message if the archive is missing.
