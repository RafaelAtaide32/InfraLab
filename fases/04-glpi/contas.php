<?php
// Executado apenas pelo PHP CLI do container, sem publicar o arquivo no servidor web.
mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
$db = new mysqli(getenv('GLPI_DB_HOST'), getenv('GLPI_DB_USER'),
                 getenv('GLPI_DB_PASSWORD'), getenv('GLPI_DB_NAME'));
$input = json_decode(trim(fgets(STDIN)), true, 512, JSON_THROW_ON_ERROR);
$db->begin_transaction();
$result = $db->query("SELECT id,name,password,is_active FROM glpi_users
    WHERE name IN ('glpi','tech','normal','post-only') FOR UPDATE");
$admin = false;
while ($user = $result->fetch_assoc()) {
    if ($user['name'] === 'glpi') {
        if (!$user['is_active']) { exit(2); }
        if ($input['init']) {
            $hash = password_hash($input['password'], PASSWORD_DEFAULT);
            $stmt = $db->prepare('UPDATE glpi_users SET password=?, password_last_update=NOW() WHERE id=?');
            $stmt->bind_param('si', $hash, $user['id']);
            $stmt->execute();
        } elseif (!password_verify($input['password'], $user['password'])) {
            exit(3);
        }
        if (!$input['init']) {
            $profile = $db->query("SELECT 1 FROM glpi_profiles_users pu
                JOIN glpi_profiles p ON p.id=pu.profiles_id
                WHERE pu.entities_id=0 AND p.name='Super-Admin'
                  AND pu.users_id=".(int)$user['id']." LIMIT 1");
            if (!$profile->num_rows) { exit(6); }
        }
        $admin = true;
    } elseif ($input['init']) {
        $db->query('UPDATE glpi_users SET is_active=0 WHERE id=' . (int)$user['id']);
    } elseif ($user['is_active']) {
        exit(4);
    }
}
if (!$admin) { exit(5); }
$db->commit();
echo "OK";
