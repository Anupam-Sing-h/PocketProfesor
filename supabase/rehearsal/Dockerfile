FROM postgrest/postgrest:v13.0.7@sha256:0a46780309a604cdc8b56c776c6e5e15788ce58174d709e40459ab5a2d44d228 AS rest
FROM ghcr.io/astral-sh/uv:0.13.17@sha256:8a8ced7a249d54afdfd379333702f195b60da67fed5c8889770fb02202ac6919 AS uv
FROM python:3.13.18-slim-bookworm@sha256:1284ed9f6807edb3fb05db99bce501971395b964ea445bc6d19d4eb5712ffeb6 AS python
ADD https://registry.npmjs.org/@supabase/cli-linux-x64/-/cli-linux-x64-3.6.0.tgz /tmp/cli.tgz
RUN python -c "import base64,hashlib; assert base64.b64encode(hashlib.sha512(open('/tmp/cli.tgz','rb').read()).digest()).decode() == '/At/BWXOj8WdUu8jISetZDCmds1pjHOO/45sA4pprXRBjxpQ5GEZoAvIVlsyV1P2aXYaql/iQcygc9gEa0drDQ=='" \
    && tar -xzf /tmp/cli.tgz -C /usr/local/bin --strip-components=2 package/bin/supabase \
    && chmod 755 /usr/local/bin/supabase
COPY pyproject.toml uv.lock /tmp/project/
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    uv export --project /tmp/project --frozen --no-default-groups --format requirements-txt \
        --output-file /tmp/requirements.txt --quiet \
    && uv pip install --no-cache --system --only-binary :all: --require-hashes -r /tmp/requirements.txt --quiet \
    && python -m pip check

FROM public.ecr.aws/supabase/postgres:17.6.1.063@sha256:178f0976b54a39237096bfa310c1a352dbc82fb1b08dda45cdb8acb5d40c1426
COPY --from=python /usr/local/ /usr/local/
COPY --from=rest /bin/postgrest /usr/local/bin/postgrest
ENV PATH=/usr/local/bin:/usr/bin:/bin LD_LIBRARY_PATH=/usr/local/lib DO_NOT_TRACK=1 HOME=/work PYTHONPATH=/work
RUN mkdir /work && chown postgres /work
WORKDIR /work
USER postgres
RUN python -V && python -m pip check && postgrest --version && supabase --version
ENTRYPOINT ["timeout", "-k", "10s", "150s", "bash", "-ec", "tar -xf - && exec bash rehearse.sh"]
CMD []
