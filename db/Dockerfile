FROM postgres:16-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends python3-venv && rm -rf /var/lib/apt/lists/* && python3 -m venv /opt/ha && /opt/ha/bin/pip install 'patroni[etcd3,psycopg3]==4.0.6' 'psycopg[binary]<3.3'
COPY patroni.yml /etc/patroni.yml
USER postgres
ENTRYPOINT ["/opt/ha/bin/patroni","/etc/patroni.yml"]
COPY --chmod=755 init-app /usr/local/bin/init-app
