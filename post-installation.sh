#!/bin/bash

# Load .env from ./geonode
GEOSERVER_PUBLIC_LOCATION=$(grep GEOSERVER_PUBLIC_LOCATION= ./geonode/.env | cut -d '=' -f2)
ADMIN_USER=$(grep GEOSERVER_ADMIN_USER= ./geonode/.env | cut -d '=' -f2)
ADMIN_PASSWORD=$(grep GEOSERVER_ADMIN_PASSWORD= ./geonode/.env | cut -d '=' -f2)

echo "Updating GeoServer admin password..."
response=$(curl -s -k -w "%{http_code}" -u "${ADMIN_USER}:geoserver" \
    -X PUT \
    -H "Content-Type: application/json" \
    -d "{ \"newPassword\": \"${ADMIN_PASSWORD}\" }" \
    "${GEOSERVER_PUBLIC_LOCATION}/rest/security/self/password")

http_status="${response: -3}"
if [ "$http_status" -eq 200 ]; then
    echo "Password updated successfully, waiting 15 seconds for GeoServer to process the password change..."
    sleep 15
fi

# Try to update the XML external entities setting
echo "Setting xmlExternalEntitiesEnabled to true in GeoServer..."
curl -s -k -u "${ADMIN_USER}:${ADMIN_PASSWORD}" \
    -X PUT \
    -H "Content-Type: application/xml" \
    -d '<global>
    <xmlExternalEntitiesEnabled>true</xmlExternalEntitiesEnabled>
    </global>' \
    "${GEOSERVER_PUBLIC_LOCATION}/rest/settings.xml"


# Co-located docker-compose dev ONLY: seed cdi/config/ from the hub's source
# files so job.sh has them on disk without hub creds. In a k8s/split deploy
# (hub and CDI VM on different hosts) this script does not run and there is no
# shared filesystem — the pipeline pulls both files over the hub config API
# instead (job.sh pull_config_from_hub, CDP-6 section 4.1 / D-4).
mkdir -p ./cdi/config
if [ -f ./app/backend/source/config/cdi_project_settings.json ]; then
    echo "Copying cdi_project_settings.json to ./cdi/config/ (co-located dev)..."
    cp ./app/backend/source/config/cdi_project_settings.json ./cdi/config/cdi_project_settings.json
fi
if [ -f ./app/backend/source/country.topojson ]; then
    echo "Copying country.topojson to ./cdi/config/ (co-located dev)..."
    cp ./app/backend/source/country.topojson ./cdi/config/country.topojson
fi

# Restart backend container in app directory to apply changes
cd app || exit
echo "Restarting backend container to apply changes..."
docker compose restart backend
docker compose exec backend python manage.py generate_administrations_seeder
docker compose exec backend python manage.py generate_config
echo "Backend container restarted."


echo "Post-installation script completed."