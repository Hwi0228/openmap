const mongoose = require('mongoose');
const bcrypt = require('bcrypt');
const User = require('./schemas/user');
const { UserTypes } = require('./utils/types');

const username = process.env.INITIAL_ADMIN_USERNAME;
const password = process.env.INITIAL_ADMIN_PASSWORD;

const main = async () => {
    if(!username && !password) {
        console.log('Initial administrator bootstrap skipped.');
        return;
    }
    if(!username || !password) {
        throw new Error('Both INITIAL_ADMIN_USERNAME and INITIAL_ADMIN_PASSWORD must be set.');
    }
    if(!/^[a-zA-Z][a-zA-Z0-9_]{2,31}$/.test(username)) {
        throw new Error('INITIAL_ADMIN_USERNAME is not a valid TheTree username.');
    }

    await mongoose.connect(process.env.MONGODB_URL, {
        dbName: process.env.MONGODB_DATABASE
    });

    try {
        const passwordHash = await bcrypt.hash(password, 12);
        let user = await User.findOne({
            name: username,
            type: UserTypes.Account
        });

        if(user) {
            user.password = passwordHash;
            user.email ||= `${username.toLowerCase()}@users.invalid`;
            user.permissions = [...new Set([
                ...(user.permissions || []),
                'member',
                'developer'
            ])];
            user.usePasswordlessLogin = false;
            await user.save();
            console.log(`Initial administrator credentials updated for ${username}.`);
        } else {
            await User.create({
                name: username,
                email: `${username.toLowerCase()}@users.invalid`,
                password: passwordHash,
                permissions: ['member', 'developer'],
                type: UserTypes.Account,
                usePasswordlessLogin: false
            });
            console.log(`Initial administrator account created: ${username}.`);
        }
    } finally {
        await mongoose.disconnect();
    }
};

main().catch(error => {
    console.error('Initial administrator bootstrap failed:', error.message);
    process.exitCode = 1;
});
