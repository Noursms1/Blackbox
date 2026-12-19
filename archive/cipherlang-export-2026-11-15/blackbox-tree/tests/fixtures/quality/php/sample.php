<?php
namespace App;

use Math\Util;

class Repo {
    public function load($k) {
        if ($k > 0) {
            return save($k);
        }
        return 0;
    }
}

function save($k) {
    return $k;
}

// function ghost() {} in comment must not appear
