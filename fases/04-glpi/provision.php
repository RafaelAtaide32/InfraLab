<?php
// Bootstrap local com o mesmo kernel do bin/console do GLPI 11.
require_once '/var/www/glpi/vendor/autoload.php';
$kernel = new Glpi\Kernel\Kernel();
$kernel->boot();
$_SESSION['glpi_currenttime'] = date('Y-m-d H:i:s');
$_SESSION['glpiactive_entity'] = 0;
$input = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);

function ensureItem(string $type, array $filter, array $fields = []): int {
    $model = new $type();
    $rows = $model->find($filter);
    if (count($rows) > 1) { throw new RuntimeException("Ambiguidade em $type"); }
    if ($rows) { return (int)reset($rows)['id']; }
    $id = $model->add($filter + $fields);
    if (!$id) { throw new RuntimeException("Falha em $type"); }
    return (int)$id;
}

function inventory(array $input): array {
    $computer = ensureItem(Computer::class, ['entities_id'=>0, 'name'=>'InfraLab - host Docker'],
                           ['comment'=>$input['system']]);
    $result = ['Computer'=>$computer];
    foreach ($input['assets'] as $service=>$asset) {
        $software = ensureItem(Software::class, ['entities_id'=>0, 'name'=>'InfraLab - '.$service]);
        $version = ensureItem(SoftwareVersion::class,
            ['softwares_id'=>$software, 'name'=>$asset],
            ['entities_id'=>0, 'comment'=>'Identificação coletada do Docker local']);
        $result[$service] = ensureItem(Item_SoftwareVersion::class,
            ['itemtype'=>'Computer','items_id'=>$computer,'softwareversions_id'=>$version]);
    }
    return $result;
}

function integration(array $input): array {
    $profileName = 'InfraLab chamados';
    $login = 'infralab-zabbix';
    $owner = 'InfraLab GLPI bridge '.$input['owner'];
    foreach ([Profile::class=>$profileName, User::class=>$login, APIClient::class=>$login] as $type=>$name) {
        foreach ((new $type())->find(['name'=>$name]) as $row) {
            if (($row['comment'] ?? '') !== $owner) {
                throw new RuntimeException("Nome ocupado em $type");
            }
        }
    }
    $profile = ensureItem(Profile::class, ['name'=>$profileName],
                          ['interface'=>'helpdesk','comment'=>$owner,'is_default'=>0]);
    $rights = array_fill_keys(array_keys(ProfileRight::getAllPossibleRights()), 0);
    $rights['ticket'] = Ticket::READMY | CREATE;
    $rights['followup'] = ITILFollowup::ADDMY | ITILFollowup::SEEPUBLIC;
    ProfileRight::updateProfileRights($profile, $rights);
    $pass = 'Az1!'.bin2hex(random_bytes(24));
    $uid = ensureItem(User::class, ['name'=>$login],
        ['entities_id'=>0, 'authtype'=>Auth::DB_GLPI, 'is_active'=>1, 'comment'=>$owner,
         'password'=>$pass, 'password2'=>$pass, 'api_token'=>$input['user'],
         'api_token_date'=>$_SESSION['glpi_currenttime']]);
    $link = new Profile_User();
    ensureItem(Profile_User::class, ['users_id'=>$uid,'profiles_id'=>$profile,'entities_id'=>0],
               ['is_dynamic'=>0,'is_recursive'=>0]);
    foreach ($link->find(['users_id'=>$uid]) as $row) {
        if ((int)$row['profiles_id'] !== $profile || (int)$row['entities_id'] !== 0 || $row['is_recursive']) {
            if (!$link->delete(['id'=>$row['id']], true)) {
                throw new RuntimeException('Falha ao restringir perfil');
            }
        }
    }
    $user = new User();
    $user->getFromDB($uid);
    if (!$user->fields['is_active'] || !(new GLPIKey())->decrypt($user->fields['api_token'])) {
        throw new RuntimeException('Usuário sem token ativo');
    }
    if (!hash_equals($input['user'], (new GLPIKey())->decrypt($user->fields['api_token']))) {
        throw new RuntimeException('Token divergente');
    }
    ensureItem(APIClient::class, ['name'=>$login],
        ['is_active'=>1, 'comment'=>$owner, 'ipv4_range_start'=>'172.29.240.1',
         'ipv4_range_end'=>'172.29.240.254','app_token'=>$input['app']]);
    Config::setConfigurationValues('core', ['enable_api'=>1, 'enable_api_login_external_token'=>1]);
    return ['uid'=>$uid];
}

try {
    $result = isset($input['assets']) ? inventory($input) : integration($input);
    echo "\nRESULT ".json_encode($result, JSON_THROW_ON_ERROR)."\n";
} catch (Throwable $e) {
    echo "\nFAIL ".get_class($e)." ".basename($e->getFile()).":".$e->getLine()."\n";
    exit(1);
}
